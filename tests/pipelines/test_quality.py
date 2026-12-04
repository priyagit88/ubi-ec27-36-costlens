import json
from datetime import date

import pandas as pd
import pytest

from pipelines.bronze import ingest_to_bronze
from pipelines.generator.generate import main as generate
from pipelines.quality import (
    DataQualityError,
    check_provider,
    main,
    raise_on_errors,
    results_key,
    run_quality_checks,
)
from pipelines.silver import build_silver, read_bronze, read_silver
from pipelines.storage import LocalStorage

START, END = date(2026, 9, 1), date(2026, 9, 20)
PERIOD = "2026-09-01_2026-09-20"
ROWS = 480 * 20 + 400


@pytest.fixture(scope="module")
def storage(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    generate(["--days", "20", "--rows", str(ROWS), "--out", str(root / "landing")])
    s = LocalStorage(root)
    ingest_to_bronze(s, START, END, ["aws", "azure"])
    build_silver(s, START, END, ["aws", "azure"])
    return s


@pytest.fixture
def frames(storage):
    """Fresh copies of the AWS silver + bronze frames that a test may corrupt."""
    silver = read_silver(storage, "aws", PERIOD)
    bronze, _ = read_bronze(storage, "aws", PERIOD)
    return silver, bronze


def _by_name(results):
    return {r.check_name: r for r in results}


def test_clean_data_passes_all_8_checks(storage):
    results = run_quality_checks(storage, START, END, ["aws", "azure"])
    assert len(results) == 16                                   # 8 checks x 2 providers
    assert {r.status for r in results} == {"pass"}
    raise_on_errors(results)                                    # does not raise


def test_results_file_written_and_replaced(storage):
    run_quality_checks(storage, START, END, ["aws"])
    run_quality_checks(storage, START, END, ["aws"])
    saved = json.loads(storage.read_bytes(results_key("aws", PERIOD)))
    assert len(saved) == 8
    assert saved[0]["check_name"] == "required_focus_columns_present"


def test_non_numeric_cost_fails(frames):
    silver, bronze = frames
    bronze.loc[0, "lineItem/UnblendedCost"] = "12,50"
    silver.loc[0, "BilledCost"] = None                          # what Silver's coerce produces
    r = _by_name(check_provider(silver, bronze, "aws", PERIOD, "t"))
    assert r["billed_cost_numeric"].status == "fail"
    assert "12,50" in r["billed_cost_numeric"].details
    assert r["billed_cost_not_null"].failed_rows == 1


def test_bad_period_order_fails(frames):
    silver, bronze = frames
    silver.loc[:4, "ChargePeriodEnd"] = silver.loc[:4, "ChargePeriodStart"]
    r = _by_name(check_provider(silver, bronze, "aws", PERIOD, "t"))
    assert r["charge_period_start_before_end"].failed_rows == 5


def test_duplicates_and_row_count_fail(frames):
    silver, bronze = frames
    silver = pd.concat([silver, silver.head(3)], ignore_index=True)
    r = _by_name(check_provider(silver, bronze, "aws", PERIOD, "t"))
    assert r["no_duplicate_line_ids"].failed_rows == 3
    assert r["bronze_silver_row_count_match"].status == "fail"


def test_missing_required_column_fails(frames):
    silver, bronze = frames
    r = _by_name(check_provider(silver.drop(columns=["RegionId"]), bronze, "aws", PERIOD, "t"))
    assert r["required_focus_columns_present"].status == "fail"
    assert "RegionId" in r["required_focus_columns_present"].details


def test_warnings_do_not_stop(frames):
    silver, bronze = frames
    silver.loc[0, "BilledCost"] = -5.0
    silver.loc[: len(silver) // 5, "x_Team"] = "untagged"      # ~20% untagged -> below 90% coverage
    results = check_provider(silver, bronze, "aws", PERIOD, "t")
    r = _by_name(results)
    assert r["billed_cost_non_negative"].status == "warn"
    assert r["tag_coverage"].status == "warn"
    raise_on_errors(results)                                    # warnings only: no exception


def test_errors_stop_pipeline(frames):
    silver, bronze = frames
    silver.loc[0, "BilledCost"] = None
    with pytest.raises(DataQualityError, match="billed_cost_not_null"):
        raise_on_errors(check_provider(silver, bronze, "aws", PERIOD, "t"))


def test_cli_exit_codes(storage, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(storage.root))
    assert main(["--start", "2026-09-01", "--end", "2026-09-20"]) == 0
