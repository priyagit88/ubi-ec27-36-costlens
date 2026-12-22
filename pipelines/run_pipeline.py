"""Run the whole pipeline with one command (decisions.md D-031).

Stages, in order:
    [generate]  -> bronze -> silver -> quality -> gold -> anomalies -> evaluate -> publish
`generate` only runs with --generate (seeded, so the same data every time). `evaluate` is skipped when
there is no answer key (landing/anomaly_labels.csv). `publish` loads the results into PostgreSQL and is
skipped when PIPELINE_DATABASE_URL is not set (decisions.md D-038). If an error-level data quality check
fails, the run stops before Gold so bad data never reaches the dashboard, and the command exits with code 1.

Idempotent: every stage replaces its own partition, so running the same period twice gives the same
files and the same numbers. The only thing that grows is the run history: each run writes one record to
quality/pipeline_runs/<run_id>.json (status, timings, row counts, error), also copied to PostgreSQL.

    python -m pipelines.run_pipeline                      # process existing landing files
    python -m pipelines.run_pipeline --generate --seed 42 # clean clone: generate data first
    python -m pipelines.run_pipeline --focus-file data/focus_sample_100000.csv.gz   # a real FOCUS export

With --focus-file, the file is split per provider first (pipelines/focus_import.py) and, unless given, the
period and the providers come from the file. Real data has no answer key and no utilisation file, so the
evaluate stage is skipped and no synthetic usage is copied for it.
"""

import argparse
import json
import logging
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import create_engine

from pipelines.anomalies import build_cost_anomalies
from pipelines.bronze import ingest_to_bronze, period_label
from pipelines.evaluate_anomalies import run_evaluation
from pipelines.generator.config import GeneratorConfig
from pipelines.generator.generate import main as generate_main
from pipelines.gold import build_daily_team_cost
from pipelines.log import get_logger, run_id_var, setup_logging
from pipelines.publish import database_url, publish, upsert_runs
from pipelines.quality import DataQualityError, raise_on_errors, run_quality_checks
from pipelines.silver import build_silver
from pipelines.storage import LocalStorage, StorageAdapter, get_storage

LABELS_KEY = "landing/anomaly_labels.csv"
DEFAULT_START, DEFAULT_END, DEFAULT_PROVIDERS = date(2026, 9, 1), date(2026, 11, 29), ["aws", "azure"]

log = get_logger("run")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_run_id() -> str:
    # Timestamp first so records sort by time; short random suffix so two runs in one second never clash.
    return f"run-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"


def run_key(run_id: str) -> str:
    return f"quality/pipeline_runs/{run_id}.json"


# --- one function per stage: do the work, return a small summary for the run record ---------------------

def _generate(storage, start, end, providers, seed, rows):
    """The generator writes files; for S3 it writes to a temporary folder, then uploads to landing/."""
    days = (end - start).days + 1

    def argv(out: Path) -> list[str]:
        return ["--seed", str(seed), "--start", start.isoformat(), "--days", str(days),
                "--rows", str(rows), "--providers", ",".join(providers), "--out", str(out)]

    if isinstance(storage, LocalStorage):
        files = [p.name for p in generate_main(argv(storage.root / "landing"))]
    else:
        with tempfile.TemporaryDirectory() as tmp:
            files = [p.name for p in generate_main(argv(Path(tmp)))]
            for path in sorted(Path(tmp).rglob("*")):
                if path.is_file():
                    storage.write_bytes(f"landing/{path.relative_to(tmp).as_posix()}", path.read_bytes())
    return {"files": files, "seed": seed, "rows_per_provider": rows}


def _import_focus(storage, focus_file, start, end):
    from pipelines.focus_import import import_focus_file
    return import_focus_file(storage, focus_file, start, end)


def _bronze(storage, start, end, providers, include_usage=True):
    results = ingest_to_bronze(storage, start, end, providers, include_usage=include_usage)
    return {"rows": {r.source: r.rows for r in results}}


def _silver(storage, start, end, providers):
    return {"rows": {p: len(df) for p, df in build_silver(storage, start, end, providers).items()}}


def _quality(storage, start, end, providers):
    results = run_quality_checks(storage, start, end, providers)
    summary = {
        "checks": len(results),
        "passed": sum(r.status == "pass" for r in results),
        "warnings": sum(r.status == "warn" for r in results),
        "failed": sum(r.status == "fail" for r in results),
    }
    raise_on_errors(results)           # raises DataQualityError -> the run stops here
    return summary


def _gold(storage, start, end, providers):
    gold = build_daily_team_cost(storage, start, end, providers)
    return {
        "rows": {p: len(df) for p, df in gold.items()},
        "billed_cost": round(sum(float(df["billed_cost"].sum()) for df in gold.values()), 2),
    }


def _anomalies(storage, start, end, providers):
    found = build_cost_anomalies(storage, start, end, providers)
    return {"anomalous_days": {p: len(df) for p, df in found.items()}}


def _evaluate(storage, start, end, providers):
    report = run_evaluation(storage, start, end, providers)
    return {"recall": report["recall"], "precision": report["precision"],
            "caught": report["caught"], "planted": report["planted"]}


def _publish(storage, start, end, providers):
    engine = create_engine(database_url())
    try:
        return publish(storage, engine, start, end, providers)
    finally:
        engine.dispose()


def _save_run_to_database(record: dict) -> None:
    """Copy the finished run record (failed runs too) to PostgreSQL, if one is configured."""
    if not database_url():
        return
    engine = create_engine(database_url())
    try:
        upsert_runs(engine, [record])
    except Exception as exc:    # the record is already saved to storage; the next publish retries
        log.warning(f"could not save the run record to the database: {exc}")
    finally:
        engine.dispose()


# --- the runner ---------------------------------------------------------------------------------------

def run_pipeline(
    storage: StorageAdapter,
    start: date | None,
    end: date | None,
    providers: list[str] | None,
    generate: bool = False,
    seed: int = GeneratorConfig().seed,
    rows: int = GeneratorConfig().rows_per_provider,
    focus_file: str | None = None,
) -> dict:
    """Run every stage in order and return the run record (also saved to storage).

    start, end and providers may be None only with focus_file: they are then read from the file."""
    if not focus_file:
        start, end, providers = start or DEFAULT_START, end or DEFAULT_END, providers or DEFAULT_PROVIDERS
    elif bool(start) != bool(end):
        raise ValueError("give both --start and --end, or neither (they are then read from the file)")
    stages: list[tuple[str, Callable[[], dict]]] = []
    if generate:
        stages.append(("generate", lambda: _generate(storage, start, end, providers, seed, rows)))
    if focus_file:
        stages.append(("import_focus", lambda: _import_focus(storage, focus_file, start, end)))
    stages += [
        ("bronze", lambda: _bronze(storage, start, end, providers, include_usage=not focus_file)),
        ("silver", lambda: _silver(storage, start, end, providers)),
        ("quality", lambda: _quality(storage, start, end, providers)),
        ("gold", lambda: _gold(storage, start, end, providers)),
        ("anomalies", lambda: _anomalies(storage, start, end, providers)),
        ("evaluate", lambda: _evaluate(storage, start, end, providers)),
        ("publish", lambda: _publish(storage, start, end, providers)),
    ]

    record = {
        "run_id": new_run_id(),
        "period": period_label(start, end) if start else "from-file",
        "providers": providers or [],
        "generate": generate,
        "status": "running",
        "started_at": _now(),
        "finished_at": None,
        "duration_seconds": None,
        "error": None,
        "stages": [],
    }
    # Every log line written during the run, by any stage, carries this run's ID (pipelines/log.py).
    token = run_id_var.set(record["run_id"])
    try:
        t0 = time.perf_counter()
        for name, work in stages:
            if record["status"] == "failed":
                record["stages"].append({"name": name, "status": "skipped", "seconds": 0.0, "summary": {}})
                continue
            if name == "evaluate" and (focus_file or not storage.exists(LABELS_KEY)):
                reason = "real FOCUS data has no answer key" if focus_file else "no answer key in landing/"
                record["stages"].append({"name": name, "status": "skipped", "seconds": 0.0,
                                         "summary": {"reason": reason}})
                continue
            if name == "publish" and not database_url():
                record["stages"].append({"name": name, "status": "skipped", "seconds": 0.0,
                                         "summary": {"reason": "PIPELINE_DATABASE_URL not set"}})
                continue

            s0 = time.perf_counter()
            try:
                summary, status = work(), "succeeded"
            except Exception as exc:    # any stage error is recorded in the run record, then the run stops
                summary, status = {}, "failed"
                record["status"] = "failed"
                record["error"] = f"{name}: {type(exc).__name__}: {exc}"
                if isinstance(exc, DataQualityError):
                    summary = {"reason": "error-level data quality check failed; Gold not built"}
            if name == "import_focus" and status == "succeeded":
                # The stages below read these names when they run, so they use the file's period.
                start = start or date.fromisoformat(summary["start"])
                end = end or date.fromisoformat(summary["end"])
                providers = providers or summary["providers"]
                record["period"], record["providers"] = period_label(start, end), providers
            seconds = round(time.perf_counter() - s0, 2)
            record["stages"].append({"name": name, "status": status, "seconds": seconds, "summary": summary})
            log.log(logging.ERROR if status == "failed" else logging.INFO,
                    f"{name} {status} in {seconds:.2f}s {json.dumps(summary)}")

        if record["status"] == "running":
            record["status"] = "succeeded"
        record["finished_at"] = _now()
        record["duration_seconds"] = round(time.perf_counter() - t0, 2)
        storage.write_bytes(run_key(record["run_id"]), json.dumps(record, indent=2).encode())
        _save_run_to_database(record)
    finally:
        run_id_var.reset(token)
    return record


def main(argv: list[str] | None = None) -> int:
    defaults = GeneratorConfig()
    parser = argparse.ArgumentParser(description="Run the full CostLens data pipeline.")
    parser.add_argument("--start", type=date.fromisoformat, help=f"default {DEFAULT_START}, or from the file")
    parser.add_argument("--end", type=date.fromisoformat, help=f"default {DEFAULT_END}, or from the file")
    parser.add_argument("--providers", help="comma separated; default aws,azure, or all in the file")
    parser.add_argument("--generate", action="store_true", help="generate synthetic landing data first")
    parser.add_argument("--seed", type=int, default=defaults.seed, help="generator seed (with --generate)")
    parser.add_argument("--rows", type=int, default=defaults.rows_per_provider,
                        help="rows per provider (with --generate)")
    parser.add_argument("--focus-file", help="a FOCUS-format .csv or .csv.gz to import (split per provider)")
    args = parser.parse_args(argv)
    setup_logging()

    providers = [p.strip() for p in args.providers.split(",")] if args.providers else None
    record = run_pipeline(get_storage(), args.start, args.end, providers,
                          generate=args.generate, seed=args.seed, rows=args.rows, focus_file=args.focus_file)
    finished = (f"{record['run_id']} {record['status'].upper()} in {record['duration_seconds']}s "
                f"-> {run_key(record['run_id'])}")
    log.log(logging.INFO if record["status"] == "succeeded" else logging.ERROR, finished)
    if record["error"]:
        log.error(f"error: {record['error']}")
    return 0 if record["status"] == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
