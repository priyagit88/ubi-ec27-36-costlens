"""Publish stage: copy the pipeline's results into PostgreSQL for the API and dashboard (decisions.md D-038).

What is loaded:
    gold/daily_team_cost      -> daily_team_cost
    gold/cost_anomalies       -> cost_anomalies
    quality/dq_results        -> dq_results
    quality/pipeline_runs/*   -> pipeline_runs   (run history, upserted by run_id)

Idempotent: for each provider + period the old rows are deleted and the new ones inserted inside ONE
transaction, so re-runs give identical tables and a failure leaves the previous data untouched.
The tables are created by the backend's Alembic migrations; here they are only read from the database
(reflected), so the pipeline doesn't depend on backend code.

The database is chosen by PIPELINE_DATABASE_URL. When it is not set (laptop runs, most tests) the stage
is skipped. Manual run:
    python -m pipelines.publish --start 2026-09-01 --end 2026-11-29
"""

import argparse
import json
import os
from datetime import date, datetime

import pandas as pd
from sqlalchemy import Engine, MetaData, create_engine, delete
from sqlalchemy.dialects.postgresql import insert

from pipelines.bronze import period_label
from pipelines.gold import read_gold
from pipelines.quality import results_key
from pipelines.storage import StorageAdapter, get_storage

TABLES = ["daily_team_cost", "cost_anomalies", "dq_results", "pipeline_runs"]
RUNS_PREFIX = "quality/pipeline_runs"


def database_url() -> str | None:
    return os.getenv("PIPELINE_DATABASE_URL") or None


def _reflect(engine: Engine) -> MetaData:
    meta = MetaData()
    meta.reflect(engine, only=TABLES)       # fails clearly if the migrations have not run yet
    return meta


def _records(df: pd.DataFrame, period: str) -> list[dict]:
    rows = df.assign(period=period).to_dict("records")
    for row in rows:                        # parquet dates may come back as Timestamps
        if isinstance(row.get("usage_date"), pd.Timestamp):
            row["usage_date"] = row["usage_date"].date()
    return rows


def _run_row(record: dict) -> dict:
    """A run record JSON (pipelines/run_pipeline.py) as a pipeline_runs row."""
    return {
        "run_id": record["run_id"],
        "period": record["period"],
        "providers": ",".join(record["providers"]),
        "generate": record["generate"],
        "status": record["status"],
        "started_at": datetime.fromisoformat(record["started_at"]),
        "finished_at": datetime.fromisoformat(record["finished_at"]) if record["finished_at"] else None,
        "duration_seconds": record["duration_seconds"],
        "error": record["error"],
        "stages": record["stages"],
    }


def upsert_runs(engine: Engine, records: list[dict]) -> int:
    if not records:
        return 0
    runs = _reflect(engine).tables["pipeline_runs"]
    stmt = insert(runs).values([_run_row(r) for r in records])
    stmt = stmt.on_conflict_do_update(
        index_elements=["run_id"],
        set_={c: stmt.excluded[c] for c in ("status", "finished_at", "duration_seconds", "error", "stages")},
    )
    with engine.begin() as conn:
        conn.execute(stmt)
    return len(records)


def publish(storage: StorageAdapter, engine: Engine, start: date, end: date, providers: list[str]) -> dict:
    period = period_label(start, end)
    tables = _reflect(engine).tables
    loaded = {"daily_team_cost": 0, "cost_anomalies": 0, "dq_results": 0}

    with engine.begin() as conn:            # one transaction: all of it or none of it
        for provider in providers:
            for name in ("daily_team_cost", "cost_anomalies"):
                table = tables[name]
                rows = _records(read_gold(storage, name, provider, period), period)
                conn.execute(delete(table).where(table.c.provider == provider, table.c.period == period))
                if rows:
                    conn.execute(table.insert(), rows)
                loaded[name] += len(rows)

            dq = tables["dq_results"]
            results = json.loads(storage.read_bytes(results_key(provider, period)))
            for r in results:
                r["run_at"] = datetime.fromisoformat(r["run_at"])
            conn.execute(delete(dq).where(dq.c.provider == provider, dq.c.period == period))
            conn.execute(dq.insert(), results)
            loaded["dq_results"] += len(results)

    history = [json.loads(storage.read_bytes(k)) for k in storage.list(RUNS_PREFIX) if k.endswith(".json")]
    loaded["pipeline_runs"] = upsert_runs(engine, history)
    return loaded


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Load pipeline results into PostgreSQL.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)

    url = database_url()
    if not url:
        raise SystemExit("PIPELINE_DATABASE_URL is not set")
    engine = create_engine(url)
    try:
        loaded = publish(get_storage(), engine, args.start, args.end, args.providers.split(","))
    finally:
        engine.dispose()
    print(f"[publish] {loaded}")
    return loaded


if __name__ == "__main__":
    main()
