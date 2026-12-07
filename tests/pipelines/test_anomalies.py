from datetime import date, timedelta

import pandas as pd
import pytest

from pipelines.anomalies import ANOMALY_COLUMNS, build_cost_anomalies, detect, main, score_series, severity
from pipelines.bronze import ingest_to_bronze
from pipelines.evaluate_anomalies import evaluate, run_evaluation
from pipelines.evaluate_anomalies import main as evaluate_main
from pipelines.generator.generate import main as generate
from pipelines.gold import build_daily_team_cost, read_gold
from pipelines.silver import build_silver
from pipelines.storage import LocalStorage

START = date(2026, 9, 1)            # a Tuesday
DAYS = 60
END = START + timedelta(days=DAYS - 1)
PERIOD = f"{START}_{END}"
SERIES = {"provider": "aws", "team": "payments", "environment": "prod", "service_name": "Amazon EC2"}


def gold_series(costs: list[float]) -> pd.DataFrame:
    """A hand-made Gold series: one row per day starting on START."""
    return pd.DataFrame(
        {
            "usage_date": [START + timedelta(days=i) for i in range(len(costs))],
            **SERIES,
            "cost_center": "CC-1001",
            "service_category": "Compute",
            "billed_cost": costs,
            "effective_cost": costs,
            "line_count": 1,
        }
    )


def steady(days: int) -> list[float]:
    """Weekdays cost ~100 and weekends ~50, with a little wobble so the std is not zero."""
    out = []
    for i in range(days):
        base = 50.0 if (START + timedelta(days=i)).weekday() >= 5 else 100.0
        out.append(base + (i % 3) - 1)
    return out


# ---------- unit tests on hand-made series ----------

def test_severity_bands():
    assert severity(3.0) == "medium"
    assert severity(4.99) == "medium"
    assert severity(5.0) == "high"
    assert severity(10.0) == "high"
    assert severity(10.01) == "critical"


def test_steady_series_has_no_anomalies():
    assert detect(gold_series(steady(40))).empty


def test_spike_is_flagged_with_schema_and_stable_id():
    costs = steady(40)
    costs[30] = 400.0                                   # day 30 (a Thursday) is 4x normal
    flagged = detect(gold_series(costs))
    assert list(flagged.columns) == ANOMALY_COLUMNS
    assert len(flagged) == 1
    row = flagged.iloc[0]
    assert row["usage_date"] == START + timedelta(days=30)
    assert row["actual_cost"] == 400.0
    assert row["expected_cost"] == pytest.approx(100.0, abs=1)
    assert row["severity"] == "critical"
    assert row["anomaly_id"] == detect(gold_series(costs)).iloc[0]["anomaly_id"]   # same input, same id
    assert row["anomaly_id"].startswith("anom-")


def test_today_is_not_in_its_own_baseline():
    costs = steady(40)
    costs[30] = 400.0
    scored = score_series(gold_series(costs))
    assert scored.loc[30, "expected_cost"] < 110       # would be pulled up towards 400 if day 30 was included


def test_normal_weekend_dip_is_not_an_anomaly_and_weekend_spike_is():
    costs = steady(40)
    sat = next(i for i in range(25, 40) if (START + timedelta(days=i)).weekday() == 5)
    costs[sat] = 100.0                                  # weekend at the weekday level: 2x a normal weekend
    scored = score_series(gold_series(costs))
    assert scored.loc[sat, "day_type"] == "weekend"
    assert scored.loc[sat, "expected_cost"] == pytest.approx(50.0, abs=1)   # compared with weekends only
    flagged = detect(gold_series(costs))
    assert list(flagged["usage_date"]) == [START + timedelta(days=sat)]


def test_small_noise_on_cheap_series_is_ignored():
    """z can be huge on a near-flat $0.10/day series; the 50% and $0.25 floors stop that being flagged."""
    costs = [0.10 + 0.001 * (i % 3) for i in range(30)]
    costs[20] = 0.20                                    # +100% and z > 3, but only +$0.10
    assert detect(gold_series(costs)).empty


def test_not_enough_history_means_no_score():
    scored = score_series(gold_series(steady(5)))
    assert scored["z_score"].isna().all()


def test_evaluate_counts_hits_and_misses():
    labels = pd.DataFrame(
        [
            {**SERIES, "anomaly_id": "aws-anom-01", "start_date": "2026-10-01", "end_date": "2026-10-02",
             "multiplier": 4.0},
            {**SERIES, "anomaly_id": "aws-anom-02", "start_date": "2026-10-20", "end_date": "2026-10-20",
             "multiplier": 3.0},
        ]
    )
    flagged = pd.DataFrame(
        [
            {**SERIES, "usage_date": date(2026, 10, 2), "anomaly_id": "anom-a"},    # inside anom-01
            {**SERIES, "usage_date": date(2026, 10, 10), "anomaly_id": "anom-b"},   # false alarm
        ]
    )
    report = evaluate(labels, flagged)
    assert report["caught"] == 1
    assert report["recall"] == 0.5
    assert report["precision"] == 0.5
    assert [m["anomaly_id"] for m in report["missed"]] == ["aws-anom-02"]


# ---------- end-to-end on generated data (AC-02) ----------

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    generate(["--days", str(DAYS), "--rows", str(480 * DAYS + 1000), "--anomalies", "8",
              "--out", str(root / "landing")])
    storage = LocalStorage(root)
    ingest_to_bronze(storage, START, END, ["aws", "azure"])
    build_silver(storage, START, END, ["aws", "azure"])
    build_daily_team_cost(storage, START, END, ["aws", "azure"])
    return storage, build_cost_anomalies(storage, START, END, ["aws", "azure"])


def test_recall_meets_ac02(built):
    storage, _ = built
    report = run_evaluation(storage, START, END, ["aws", "azure"])
    assert report["planted"] == 16
    assert report["recall"] >= 0.8
    assert storage.list(f"quality/anomaly_evaluation/period={PERIOD}") == [
        f"quality/anomaly_evaluation/period={PERIOD}/report.json"
    ]


def test_written_and_rerun_idempotent(built):
    storage, results = built
    build_cost_anomalies(storage, START, END, ["aws"])
    again = read_gold(storage, "cost_anomalies", "aws", PERIOD)
    assert list(again["anomaly_id"]) == list(results["aws"]["anomaly_id"])
    assert again["anomaly_id"].is_unique


def test_cli(built, monkeypatch, caplog):
    storage, _ = built
    monkeypatch.setenv("DATA_ROOT", str(storage.root))
    assert set(main(["--start", str(START), "--end", str(END)])) == {"aws", "azure"}
    report = evaluate_main(["--start", str(START), "--end", str(END)])
    assert report["recall"] >= 0.8
    # The result is logged (pipelines/log.py) by the "pipelines.evaluate" logger.
    assert any(r.name == "pipelines.evaluate" and r.getMessage().startswith("recall") for r in caplog.records)
