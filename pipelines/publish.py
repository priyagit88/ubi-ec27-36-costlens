"""Publish stage: copy the pipeline's results into PostgreSQL for the API and dashboard (decisions.md D-038).

What is loaded:
    gold/daily_team_cost      -> daily_team_cost
    gold/cost_anomalies       -> cost_anomalies
    quality/dq_results        -> dq_results
    quality/pipeline_runs/*   -> pipeline_runs   (run history, upserted by run_id)

Idempotent: everything happens inside ONE transaction, so re-runs give identical tables and a failure
leaves the previous data untouched. Per provider + period:
    daily_team_cost, dq_results -> old rows deleted, new rows inserted
    cost_anomalies              -> upserted by anomaly_id: the numbers are refreshed, but the review status
                                   users set in the app (status, note, ...) is kept; anomalies the detector
                                   no longer finds are deleted (decisions.md D-040)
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


def _upsert_anomalies(conn, table, provider: str, period: str, rows: list[dict]) -> int:
    """Insert new anomalies and refresh existing ones, leaving the user-owned status columns alone."""
    ids = [r["anomaly_id"] for r in rows]
    # Anomalies of this provider + period that the detector no longer reports
    conn.execute(delete(table).where(table.c.provider == provider, table.c.period == period,
                                     table.c.anomaly_id.not_in(ids)))
    if rows:
        stmt = insert(table).values(rows)
        pipeline_columns = [c for c in rows[0] if c != "anomaly_id"]
        stmt = stmt.on_conflict_do_update(index_elements=["anomaly_id"],
                                          set_={c: stmt.excluded[c] for c in pipeline_columns})
        conn.execute(stmt)
    return len(rows)


def publish(storage: StorageAdapter, engine: Engine, start: date, end: date, providers: list[str]) -> dict:
    period = period_label(start, end)
    tables = _reflect(engine).tables
    loaded = {"daily_team_cost": 0, "cost_anomalies": 0, "dq_results": 0}

    with engine.begin() as conn:            # one transaction: all of it or none of it
        for provider in providers:
            costs = tables["daily_team_cost"]
            rows = _records(read_gold(storage, "daily_team_cost", provider, period), period)
            conn.execute(delete(costs).where(costs.c.provider == provider, costs.c.period == period))
            if rows:
                conn.execute(costs.insert(), rows)
            loaded["daily_team_cost"] += len(rows)

            loaded["cost_anomalies"] += _upsert_anomalies(
                conn, tables["cost_anomalies"], provider, period,
                _records(read_gold(storage, "cost_anomalies", provider, period), period),
            )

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
