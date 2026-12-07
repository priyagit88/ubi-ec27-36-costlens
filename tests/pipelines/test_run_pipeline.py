import io
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from pipelines.run_pipeline import main, run_key, run_pipeline
from pipelines.storage import LocalStorage

START = date(2026, 9, 1)
DAYS = 30
END = START + timedelta(days=DAYS - 1)
PERIOD = f"{START}_{END}"
PROVIDERS = ["aws", "azure"]
ROWS = 480 * DAYS + 500          # just above one Usage line per resource-day


def data_keys(storage: LocalStorage) -> list[str]:
    """Every pipeline output except the run history, which is meant to grow."""
    keys = [k for top in ("landing", "bronze", "silver", "gold", "quality") for k in storage.list(top)]
    return [k for k in keys if not k.startswith("quality/pipeline_runs/")]


def parquet(storage: LocalStorage, key: str) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(storage.read_bytes(key)))


def stage(record: dict, name: str) -> dict:
    return next(s for s in record["stages"] if s["name"] == name)


@pytest.fixture(scope="module")
def two_runs(tmp_path_factory):
    storage = LocalStorage(tmp_path_factory.mktemp("data"))
    first = run_pipeline(storage, START, END, PROVIDERS, generate=True, rows=ROWS)
    snapshot = {k: storage.read_bytes(k) for k in data_keys(storage) if k.endswith(".parquet")}
    second = run_pipeline(storage, START, END, PROVIDERS, generate=True, rows=ROWS)
    return storage, first, second, snapshot


def test_full_run_succeeds_and_records_every_stage(two_runs):
    storage, first, _, _ = two_runs
    assert first["status"] == "succeeded" and first["error"] is None
    assert [s["name"] for s in first["stages"]] == [
        "generate", "bronze", "silver", "quality", "gold", "anomalies", "evaluate", "publish"]
    assert all(s["status"] == "succeeded" for s in first["stages"][:-1])
    # No PIPELINE_DATABASE_URL in these tests, so publish is skipped (tests/pipelines/test_publish.py).
    assert stage(first, "publish") == {"name": "publish", "status": "skipped", "seconds": 0.0,
                                       "summary": {"reason": "PIPELINE_DATABASE_URL not set"}}
    assert stage(first, "silver")["summary"]["rows"] == {"aws": ROWS, "azure": ROWS}
    assert stage(first, "quality")["summary"]["failed"] == 0
    saved = json.loads(storage.read_bytes(run_key(first["run_id"])))
    assert saved == first


def test_rerun_is_idempotent(two_runs):
    storage, first, second, snapshot = two_runs
    assert second["status"] == "succeeded"
    # Same files (no duplicates), same row counts, same totals, same anomaly ids.
    assert sorted(snapshot) == sorted(k for k in data_keys(storage) if k.endswith(".parquet"))
    for key, before in snapshot.items():
        pd.testing.assert_frame_equal(pd.read_parquet(io.BytesIO(before)), parquet(storage, key))
    for name in ("bronze", "silver", "gold", "anomalies", "evaluate"):
        assert stage(first, name)["summary"] == stage(second, name)["summary"]
    # The run history is the only thing that grows: one record per run.
    assert first["run_id"] != second["run_id"]
    assert len(storage.list("quality/pipeline_runs")) == 2


def test_error_level_dq_failure_stops_before_gold(two_runs, tmp_path):
    source, _, _, _ = two_runs
    storage = LocalStorage(tmp_path)
    for key in source.list("landing"):
        storage.write_bytes(key, source.read_bytes(key))
    # Corrupt one AWS cost value so the "billed_cost_numeric" error check fails.
    key = next(k for k in storage.list("landing/aws") if k.endswith(".csv"))
    raw = pd.read_csv(io.BytesIO(storage.read_bytes(key)), dtype=str, keep_default_na=False)
    raw.loc[0, "lineItem/UnblendedCost"] = "not-a-number"
    storage.write_bytes(key, raw.to_csv(index=False).encode())

    record = run_pipeline(storage, START, END, PROVIDERS)
    assert record["status"] == "failed"
    assert record["error"].startswith("quality: DataQualityError")
    assert stage(record, "quality")["status"] == "failed"
    later = ("gold", "anomalies", "evaluate", "publish")
    assert [stage(record, n)["status"] for n in later] == ["skipped"] * 4
    assert storage.list("gold") == []
    assert storage.exists(run_key(record["run_id"]))       # failed runs are recorded too


def test_missing_landing_files_fail_cleanly(tmp_path):
    record = run_pipeline(LocalStorage(tmp_path), START, END, PROVIDERS)
    assert record["status"] == "failed"
    assert "run the generator first" in record["error"]
    assert stage(record, "bronze")["status"] == "failed"


def test_evaluate_skipped_without_answer_key(two_runs, tmp_path):
    source, _, _, _ = two_runs
    storage = LocalStorage(tmp_path)
    for key in source.list("landing"):
        if not key.endswith("anomaly_labels.csv"):
            storage.write_bytes(key, source.read_bytes(key))
    record = run_pipeline(storage, START, END, PROVIDERS)
    assert record["status"] == "succeeded"
    assert stage(record, "evaluate")["status"] == "skipped"


def test_cli_exit_codes(two_runs, tmp_path, monkeypatch, capsys):
    source, _, _, _ = two_runs
    monkeypatch.setenv("DATA_ROOT", str(source.root))
    assert main(["--start", str(START), "--end", str(END)]) == 0
    # The command logs JSON lines (pipelines/log.py); the last one says how the run ended.
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    assert "SUCCEEDED" in lines[-1]["message"] and lines[-1]["level"] == "INFO"
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))         # empty folder: no landing files
    assert main(["--start", str(START), "--end", str(END)]) == 1
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    assert lines[-1]["level"] == "ERROR" and "error: bronze" in lines[-1]["message"]
