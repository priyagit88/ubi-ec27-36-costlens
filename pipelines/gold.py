"""Gold layer: business-ready daily cost per team / environment / service / provider (FR-M03).

One row per (usage_date, provider, team, environment, cost_center, service_name, service_category),
with billed_cost (list price), effective_cost (after discounts) and line_count (how many Silver
lines were summed). Column names are snake_case because this table is loaded into PostgreSQL.

Output (decisions.md D-029):
    gold/daily_team_cost/provider=<p>/period=<start>_<end>/part.parquet   (replaced on each run)

    python -m pipelines.gold --start 2026-09-01 --end 2026-11-29 --providers aws,azure
"""

import argparse
import io
from datetime import date

import pandas as pd

from pipelines.bronze import period_label
from pipelines.log import get_logger, setup_logging
from pipelines.silver import read_silver
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("gold")

GRAIN = ["usage_date", "provider", "team", "environment", "cost_center", "service_name", "service_category"]
GOLD_COLUMNS = [*GRAIN, "billed_cost", "effective_cost", "line_count"]


def aggregate_daily(silver: pd.DataFrame, provider: str | None = None) -> pd.DataFrame:
    """Sum Silver lines into one row per day and team/environment/service.

    `provider` is the partition key (aws, azure, oracle, ...). A FOCUS file says "Microsoft" in
    ProviderName, so the key, not the name, is what the API filters on."""
    df = pd.DataFrame(
        {
            # Daily charges start at 00:00 UTC, so the UTC calendar date is the usage day.
            "usage_date": silver["ChargePeriodStart"].dt.tz_convert("UTC").dt.date,
            "provider": provider or silver["ProviderName"].str.lower(),
            "team": silver["x_Team"],
            "environment": silver["x_Environment"],
            "cost_center": silver["x_CostCenter"],
            "service_name": silver["ServiceName"],
            "service_category": silver["ServiceCategory"],
            "billed_cost": silver["BilledCost"],
            "effective_cost": silver["EffectiveCost"],
        }
    )
    gold = (
        df.groupby(GRAIN, as_index=False)
        .agg(
            billed_cost=("billed_cost", "sum"),
            effective_cost=("effective_cost", "sum"),
            line_count=("billed_cost", "size"),
        )
        .sort_values(GRAIN, ignore_index=True)
    )
    gold["billed_cost"] = gold["billed_cost"].round(6)
    gold["effective_cost"] = gold["effective_cost"].round(6)
    return gold[GOLD_COLUMNS]


def gold_key(table: str, provider: str, period: str) -> str:
    return f"gold/{table}/provider={provider}/period={period}/part.parquet"


def write_gold(storage: StorageAdapter, table: str, provider: str, period: str, df: pd.DataFrame) -> str:
    key = gold_key(table, provider, period)
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False)
    storage.delete_prefix(key.rsplit("/", 1)[0])          # replace the partition: idempotent
    storage.write_bytes(key, buffer.getvalue())
    return key


def read_gold(storage: StorageAdapter, table: str, provider: str, period: str) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(storage.read_bytes(gold_key(table, provider, period))))


def build_daily_team_cost(
    storage: StorageAdapter, start: date, end: date, providers: list[str]
) -> dict[str, pd.DataFrame]:
    period = period_label(start, end)
    results = {}
    for provider in providers:
        gold = aggregate_daily(read_silver(storage, provider, period), provider)
        write_gold(storage, "daily_team_cost", provider, period, gold)
        results[provider] = gold
    return results


def main(argv: list[str] | None = None) -> dict[str, pd.DataFrame]:
    parser = argparse.ArgumentParser(description="Build Gold daily_team_cost from Silver.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)
    setup_logging()

    results = build_daily_team_cost(get_storage(), args.start, args.end, args.providers.split(","))
    for provider, df in results.items():
        log.info(f"{provider}: {len(df)} daily_team_cost rows, billed ${df['billed_cost'].sum():,.2f}")
    return results


if __name__ == "__main__":
    main()
