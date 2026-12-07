"""Measure the anomaly detector against the planted spikes (AC-02: recall >= 80%).

A planted spike counts as caught if its provider + team + environment + service is flagged on ANY
day inside its spike window. Precision = share of flagged days that fall inside some planted window.
The report is saved to quality/anomaly_evaluation/period=<start>_<end>/report.json (evidence for the
runbook) and printed.

    python -m pipelines.evaluate_anomalies --start 2026-09-01 --end 2026-11-29
"""

import argparse
import io
import json
from datetime import date

import pandas as pd

from pipelines.anomalies import SERIES_KEYS
from pipelines.bronze import period_label
from pipelines.gold import read_gold
from pipelines.log import get_logger, setup_logging
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("evaluate")


def evaluate(labels: pd.DataFrame, flagged: pd.DataFrame) -> dict:
    planted = labels.rename(columns={"anomaly_id": "planted_id"})
    planted["start_date"] = pd.to_datetime(planted["start_date"]).dt.date
    planted["end_date"] = pd.to_datetime(planted["end_date"]).dt.date
    detected = flagged[[*SERIES_KEYS, "usage_date", "anomaly_id"]]
    detected = detected.rename(columns={"anomaly_id": "detected_id"})

    # Join every flagged day to the planted spikes of the same series, then keep the in-window matches.
    pairs = detected.merge(planted, on=SERIES_KEYS, how="inner")
    hits = pairs[(pairs["usage_date"] >= pairs["start_date"]) & (pairs["usage_date"] <= pairs["end_date"])]

    caught = set(hits["planted_id"])
    true_flags = hits["detected_id"].nunique()
    missed = planted[~planted["planted_id"].isin(caught)].rename(columns={"planted_id": "anomaly_id"})
    return {
        "planted": len(labels),
        "caught": len(caught),
        "recall": round(len(caught) / len(labels), 4) if len(labels) else 0.0,
        "flagged_days": len(flagged),
        "flagged_days_inside_planted_windows": int(true_flags),
        "precision": round(true_flags / len(flagged), 4) if len(flagged) else 0.0,
        "missed": missed[["anomaly_id", *SERIES_KEYS, "start_date", "end_date", "multiplier"]]
        .astype(str).to_dict("records"),
    }


def run_evaluation(storage: StorageAdapter, start: date, end: date, providers: list[str]) -> dict:
    period = period_label(start, end)
    labels = pd.read_csv(io.BytesIO(storage.read_bytes("landing/anomaly_labels.csv")))
    labels = labels[labels["provider"].isin(providers)]
    flagged = pd.concat(
        [read_gold(storage, "cost_anomalies", p, period) for p in providers], ignore_index=True
    )
    report = {"period": period, "providers": providers, **evaluate(labels, flagged)}
    storage.write_bytes(f"quality/anomaly_evaluation/period={period}/report.json",
                        json.dumps(report, indent=2).encode())
    return report


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Evaluate anomaly detection against planted spikes.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)
    setup_logging()

    report = run_evaluation(get_storage(), args.start, args.end, args.providers.split(","))
    log.info(f"recall {report['recall']:.0%} "
          f"({report['caught']}/{report['planted']} planted spikes caught)")
    log.info(f"precision {report['precision']:.0%} "
          f"({report['flagged_days_inside_planted_windows']}/{report['flagged_days']} "
          f"flagged days are planted)")
    for m in report["missed"]:
        log.warning(f"missed {m['anomaly_id']}: {m['team']}/{m['environment']}/{m['service_name']} "
              f"{m['start_date']}..{m['end_date']} x{m['multiplier']}")
    return report


if __name__ == "__main__":
    main()
