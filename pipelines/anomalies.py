"""Anomaly detection on Gold daily_team_cost -> Gold cost_anomalies (FR-M04).

Method (decisions.md D-030): rolling baseline, compared like with like.
- A "series" is one provider + team + environment + service, one value (billed_cost) per day.
- Weekdays are compared only with earlier weekdays, weekends only with earlier weekends,
  because non-prod spend normally halves at weekends.
- Baseline = mean and standard deviation of the previous 14 days of the same day type
  (today is never part of its own baseline). At least 4 earlier days are needed.
- A day is an anomaly when ALL three hold:
    z = (actual - mean) / std >= 3        (unusual for this series)
    actual - mean >= 50% of mean          (big enough to matter, works for $1/day and $100/day series)
    actual - mean >= $0.25                (ignore cent-level noise on near-zero series)
- Severity by z: medium 3-5, high 5-10, critical > 10.

    python -m pipelines.anomalies --start 2026-09-01 --end 2026-11-29 --providers aws,azure
"""

import argparse
import hashlib
from datetime import date

import numpy as np
import pandas as pd

from pipelines.bronze import period_label
from pipelines.gold import read_gold, write_gold
from pipelines.log import get_logger, setup_logging
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("anomalies")

SERIES_KEYS = ["provider", "team", "environment", "service_name"]
WINDOW = 14
MIN_HISTORY = 4
Z_THRESHOLD = 3.0
MIN_RELATIVE_DELTA = 0.5      # at least 50% above the expected cost
MIN_DELTA = 0.25              # and at least $0.25 above it

ANOMALY_COLUMNS = [
    "anomaly_id", "usage_date", "day_type", "provider", "team", "environment", "cost_center",
    "service_name", "service_category", "actual_cost", "expected_cost", "baseline_std",
    "cost_delta", "z_score", "severity",
]


def severity(z: float) -> str:
    if z > 10:
        return "critical"
    if z >= 5:
        return "high"
    return "medium"


def _anomaly_id(row: pd.Series) -> str:
    """Stable id: the same series and day always get the same id, so re-runs don't create new ones."""
    key = f"{row['provider']}|{row['team']}|{row['environment']}|{row['service_name']}|{row['usage_date']}"
    return "anom-" + hashlib.sha256(key.encode()).hexdigest()[:12]


def _previous_days(s: pd.Series):
    """Rolling window over the earlier days only (shift(1) drops today)."""
    return s.shift(1).rolling(WINDOW, min_periods=MIN_HISTORY)


def score_series(gold: pd.DataFrame) -> pd.DataFrame:
    """Add expected_cost, baseline_std and z_score to every Gold row."""
    df = gold.sort_values([*SERIES_KEYS, "usage_date"]).reset_index(drop=True)
    day_of_week = pd.to_datetime(df["usage_date"]).dt.day_of_week      # Monday=0 ... Sunday=6
    df["day_type"] = np.where(day_of_week >= 5, "weekend", "weekday")

    grouped = df.groupby([*SERIES_KEYS, "day_type"], sort=False)["billed_cost"]
    # shift(1) moves the window back one step, so today is never included in its own baseline.
    df["expected_cost"] = grouped.transform(lambda s: _previous_days(s).mean())
    df["baseline_std"] = grouped.transform(lambda s: _previous_days(s).std())
    df["cost_delta"] = df["billed_cost"] - df["expected_cost"]
    df["z_score"] = df["cost_delta"] / df["baseline_std"].replace(0, np.nan)
    return df


def detect(gold: pd.DataFrame) -> pd.DataFrame:
    """Return only the anomalous days, in the cost_anomalies schema."""
    df = score_series(gold)
    is_anomaly = (
        (df["z_score"] >= Z_THRESHOLD)
        & (df["cost_delta"] >= MIN_RELATIVE_DELTA * df["expected_cost"])
        & (df["cost_delta"] >= MIN_DELTA)
    )
    flagged = df[is_anomaly].copy()
    flagged = flagged.rename(columns={"billed_cost": "actual_cost"})
    flagged["severity"] = flagged["z_score"].map(severity)
    flagged["anomaly_id"] = flagged.apply(_anomaly_id, axis=1)
    for col in ("expected_cost", "baseline_std", "cost_delta", "actual_cost"):
        flagged[col] = flagged[col].round(4)
    flagged["z_score"] = flagged["z_score"].round(2)
    return flagged[ANOMALY_COLUMNS].sort_values(["usage_date", "z_score"], ascending=[True, False],
                                                ignore_index=True)


def build_cost_anomalies(
    storage: StorageAdapter, start: date, end: date, providers: list[str]
) -> dict[str, pd.DataFrame]:
    period = period_label(start, end)
    results = {}
    for provider in providers:
        anomalies = detect(read_gold(storage, "daily_team_cost", provider, period))
        write_gold(storage, "cost_anomalies", provider, period, anomalies)
        results[provider] = anomalies
    return results


def main(argv: list[str] | None = None) -> dict[str, pd.DataFrame]:
    parser = argparse.ArgumentParser(description="Detect cost anomalies in Gold daily_team_cost.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)
    setup_logging()

    results = build_cost_anomalies(get_storage(), args.start, args.end, args.providers.split(","))
    for provider, df in results.items():
        counts = df["severity"].value_counts().to_dict()
        log.info(f"{provider}: {len(df)} anomalous days {counts}")
    return results


if __name__ == "__main__":
    main()
