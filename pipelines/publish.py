"""Publish stage: copy the pipeline's results into PostgreSQL for the API and dashboard (decisions.md D-038).

What is loaded:
    silver/billing_focus      -> billing_focus   (FOCUS line items, columns in snake_case, decisions.md D-048)
    gold/daily_team_cost      -> daily_team_cost
    gold/cost_anomalies       -> cost_anomalies
    quality/dq_results        -> dq_results
    quality/pipeline_runs/*   -> pipeline_runs   (run history, upserted by run_id)
    bronze/usage              -> resource_usage  (utilisation metrics, read by the Optimisation Agent)

Idempotent: everything happens inside ONE transaction, so re-runs give identical tables and a failure
leaves the previous data untouched. Per provider + period:
    billing_focus, daily_team_cost, resource_usage, dq_results -> old rows deleted, new rows inserted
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
import io
import json
import os
from datetime import date, datetime

import pandas as pd
from sqlalchemy import Engine, MetaData, create_engine, delete
from sqlalchemy.dialects.postgresql import insert

from pipelines.bronze import period_label
from pipelines.gold import read_gold
from pipelines.log import get_logger, setup_logging
from pipelines.quality import results_key
from pipelines.silver import read_silver
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("publish")

TABLES = ["billing_focus", "daily_team_cost", "cost_anomalies", "dq_results", "pipeline_runs",
          "resource_usage"]
RUNS_PREFIX = "quality/pipeline_runs"


def database_url() -> str | None:
    return os.getenv("PIPELINE_DATABASE_URL") or None


def _reflect(engine: Engine) -> MetaData:
    meta = MetaData()
    meta.reflect(engine, only=TABLES)       # fails clearly if the migrations have not run yet
    return meta


def _fit(table, rows: list[dict]) -> list[dict]:
    """Cut text longer than its column, so one odd value in a real export can't fail the whole load.
    Columns are sized for real FOCUS data (migration 0007); this is the last line of defence."""
    limits = {c.name: c.type.length for c in table.columns if getattr(c.type, "length", None)}
    cut: dict[str, int] = {}
    for row in rows:
        for name, limit in limits.items():
            value = row.get(name)
            if isinstance(value, str) and len(value) > limit:
                row[name] = value[:limit]
                cut[name] = cut.get(name, 0) + 1
    if cut:
        log.warning(f"{table.name}: values longer than their column were cut: {cut}")
    return rows


def _records(df: pd.DataFrame, period: str) -> list[dict]:
    rows = df.assign(period=period).to_dict("records")
    for row in rows:                        # parquet dates may come back as Timestamps
        if isinstance(row.get("usage_date"), pd.Timestamp):
            row["usage_date"] = row["usage_date"].date()
    return rows


# Silver (FOCUS) column -> billing_focus column. Spelled out so each mapping can be read and checked.
FOCUS_TO_DB = {
    "x_LineItemId": "line_item_id",
    "ProviderName": "provider_name",
    "BillingAccountId": "billing_account_id",
    "SubAccountId": "sub_account_id",
    "ChargePeriodStart": "charge_period_start",
    "ChargePeriodEnd": "charge_period_end",
    "ChargeCategory": "charge_category",
    "ChargeDescription": "charge_description",
    "ServiceName": "service_name",
    "ServiceCategory": "service_category",
    "ResourceId": "resource_id",
    "RegionId": "region_id",
    "ConsumedQuantity": "consumed_quantity",
    "ConsumedUnit": "consumed_unit",
    "BilledCost": "billed_cost",
    "EffectiveCost": "effective_cost",
    "BillingCurrency": "billing_currency",
    "Tags": "tags",
    "x_Team": "x_team",
    "x_Environment": "x_environment",
    "x_CostCenter": "x_cost_center",
    "x_SourceFile": "x_source_file",
}


def _focus_records(df: pd.DataFrame, provider: str, period: str) -> list[dict]:
    """Silver rows as billing_focus rows: renamed columns, Python datetimes, Tags as JSON, NaN -> NULL."""
    df = df.rename(columns=FOCUS_TO_DB)[list(FOCUS_TO_DB.values())]
    df = df.astype(object).where(df.notna(), None)
    rows = df.assign(provider=provider, period=period).to_dict("records")
    for row in rows:
        for column in ("charge_period_start", "charge_period_end"):
            if isinstance(row[column], pd.Timestamp):
                row[column] = row[column].to_pydatetime()
        row["tags"] = json.loads(row["tags"]) if row["tags"] else None
    return rows


def _usage_records(storage: StorageAdapter, provider: str, period: str) -> list[dict]:
    """One provider's utilisation rows from the Bronze usage file (no file: nothing to load)."""
    key = f"bronze/usage/period={period}/resource_usage.csv"
    if not storage.exists(key):
        return []
    df = pd.read_csv(io.BytesIO(storage.read_bytes(key)))
    df = df[df["provider"] == provider].drop(columns="service_category")
    df = df.rename(columns={"date": "usage_date"})
    df["usage_date"] = [date.fromisoformat(d) for d in df["usage_date"]]
    return df.assign(period=period).to_dict("records")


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
    loaded = {"billing_focus": 0, "daily_team_cost": 0, "cost_anomalies": 0, "dq_results": 0,
              "resource_usage": 0}

    with engine.begin() as conn:            # one transaction: all of it or none of it
        for provider in providers:
            focus = tables["billing_focus"]
            rows = _fit(focus, _focus_records(read_silver(storage, provider, period), provider, period))
            conn.execute(delete(focus).where(focus.c.provider == provider, focus.c.period == period))
            if rows:
                conn.execute(focus.insert(), rows)
            loaded["billing_focus"] += len(rows)

            costs = tables["daily_team_cost"]
            rows = _fit(costs, _records(read_gold(storage, "daily_team_cost", provider, period), period))
            conn.execute(delete(costs).where(costs.c.provider == provider, costs.c.period == period))
            if rows:
                conn.execute(costs.insert(), rows)
            loaded["daily_team_cost"] += len(rows)

            usage = tables["resource_usage"]
            rows = _fit(usage, _usage_records(storage, provider, period))
            conn.execute(delete(usage).where(usage.c.provider == provider, usage.c.period == period))
            if rows:
                conn.execute(usage.insert(), rows)
            loaded["resource_usage"] += len(rows)

            anomalies = tables["cost_anomalies"]
            loaded["cost_anomalies"] += _upsert_anomalies(
                conn, anomalies, provider, period,
                _fit(anomalies, _records(read_gold(storage, "cost_anomalies", provider, period), period)),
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
    setup_logging()

    url = database_url()
    if not url:
        raise SystemExit("PIPELINE_DATABASE_URL is not set")
    engine = create_engine(url)
    try:
        loaded = publish(get_storage(), engine, args.start, args.end, args.providers.split(","))
    finally:
        engine.dispose()
    log.info(f"loaded {loaded}")
    return loaded


if __name__ == "__main__":
    main()
