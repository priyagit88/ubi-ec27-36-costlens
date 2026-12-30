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

# Reference: the planted spikes in the default data (seed 42, 1 Sep to 29 Nov 2026): 20 planted, 18 found.
# Cost ($) is expected -> actual for the whole team + environment + service. Cost and severity are for the
# first flagged day.
# CPU is the main resource's 14-day average ("-": that service has no CPU figures).
#
# #   Dates      Team, environment      Service           Cost ($)         Severity  CPU   Action       Policy
# --  ---------  ---------------------  ----------------  ---------------  --------  ----  -----------  ------
# 1   16-17 Sep  web-frontend prod      DynamoDB          10.06 -> 19.98   critical  -     investigate  A
# 2   14-16 Oct  search prod            EC2               33.69 -> 66.65   critical  64%   investigate  A
# 3   25-26 Oct  payments dev           ElastiCache       0.93 -> 2.06     critical  2.4%  stop         A+I+C
# 4   4-5 Nov    ml-platform dev        Lambda            0.98 -> 2.63     critical  -     investigate  A
# 5   15-16 Nov  search dev             EC2               1.66 -> 5.82     critical  68%   investigate  A
# 6   17-18 Nov  ml-platform staging    Lambda            3.42 -> 7.07     critical  -     investigate  A
# 7   21-22 Nov  web-frontend staging   RDS               1.90 -> 7.82     critical  58%   investigate  A
# 8   21-23 Nov  web-frontend staging   S3                1.17 -> 2.31     critical  -     investigate  A
# 9   20-21 Sep  web-frontend prod      Azure Storage     6.46 -> 10.90    critical  -     investigate  A
# 10  8-9 Oct    web-frontend staging   Azure Functions   0.65 -> 1.83     critical  -     investigate  A
# 11  10-12 Oct  search dev             Azure Storage     0.30 -> 1.83     critical  -     investigate  A
# 12  15-16 Oct  data-platform prod     Azure Kubernetes  75.35 -> 146.90  critical  66%   investigate  A
# 13  22 Oct     data-platform staging  Azure SQL         1.82 -> 3.12     high      57%   investigate  A
# 14  31 Oct     web-frontend staging   Azure SQL         2.43 -> 3.85     high      69%   investigate  A
# 15  3-4 Nov    checkout prod          Azure Kubernetes  32.13 -> 79.23   critical  62%   investigate  A
# 16  13-15 Nov  search staging         Azure CDN         3.38 -> 5.41     high      -     investigate  A
# 17  22-23 Nov  web-frontend dev       Azure VMs         0.42 -> 0.71     critical  2.5%  stop         A+I+C
# 18  24-25 Nov  search staging         Azure SQL         3.96 -> 6.47     high      54%   investigate  A
#
# Policy that applies (ai/policies). The agent searches the policies itself, so it may cite other sections.
#   A = Anomaly Response: critical is acknowledged within 4 hours, high within 1 working day.
#   I = Idle Resource: average CPU below 5% over 14 days means stop.
#   C = Change Approval: the owning team's lead must approve first.
#
# Missed (2): one resource jumped, but its series total rose less than the 50% the detector needs.
#   6 Oct    web-frontend prod  EKS          3.74x on one resource, total up about 10%
#   1-3 Nov  checkout staging   ElastiCache  4.61x on one resource, total up about 40%
