import json
from datetime import date

import pandas as pd
import pytest

from pipelines.bronze import ingest_to_bronze
from pipelines.generator.generate import main as generate
from pipelines.silver import (
    REQUIRED_FOCUS_COLUMNS,
    SILVER_COLUMNS,
    UNTAGGED,
    build_silver,
    main,
    map_azure,
    normalise_tag_key,
    read_silver,
)
from pipelines.storage import LocalStorage

START, END = date(2026, 9, 1), date(2026, 9, 20)
PERIOD = "2026-09-01_2026-09-20"
ROWS = 480 * 20 + 400


@pytest.fixture(scope="module")
def silver(tmp_path_factory):
    """Generate 20 days -> Bronze -> Silver once for all tests in this file."""
    root = tmp_path_factory.mktemp("data")
    generate(["--days", "20", "--rows", str(ROWS), "--out", str(root / "landing")])
    storage = LocalStorage(root)
    ingest_to_bronze(storage, START, END, ["aws", "azure"])
    return storage, build_silver(storage, START, END, ["aws", "azure"])


def test_same_schema_for_both_providers(silver):
    _, frames = silver
    for df in frames.values():
        assert list(df.columns) == SILVER_COLUMNS
        assert set(REQUIRED_FOCUS_COLUMNS) <= set(df.columns)
        assert len(df) == ROWS                           # no rows lost or added


def test_required_columns_fully_populated(silver):
    """AC-01: 100% of required FOCUS columns populated, 0 nulls in BilledCost."""
    _, frames = silver
    for df in frames.values():
        for col in REQUIRED_FOCUS_COLUMNS:
            assert df[col].notna().all(), col
        assert (df["ChargePeriodStart"] < df["ChargePeriodEnd"]).all()


def test_costs_match_raw_exactly(silver):
    storage, frames = silver
    raw = pd.read_csv(storage.root / f"landing/aws/aws_cur_{PERIOD}.csv")
    assert frames["aws"]["BilledCost"].sum() == pytest.approx(raw["lineItem/UnblendedCost"].sum())


def test_account_id_keeps_leading_zeros(silver):
    _, frames = silver
    assert (frames["aws"]["BillingAccountId"] == "000000000001").all()


def test_tags_normalised_identically_across_providers(silver):
    _, frames = silver
    for df in frames.values():
        tagged = df[df["x_Team"] != UNTAGGED]
        keys = tagged["Tags"].map(lambda s: tuple(sorted(json.loads(s))))
        assert set(keys) == {("cost-center", "environment", "team")}


def test_untagged_rows(silver):
    _, frames = silver
    for df in frames.values():
        untagged = df[df["x_Team"] == UNTAGGED]
        assert 0.03 < len(untagged) / len(df) < 0.07
        assert (untagged["Tags"] == "{}").all()
        assert (untagged["x_Environment"] == UNTAGGED).all()


def test_azure_ids_unique_and_stable(silver):
    storage, frames = silver
    ids = frames["azure"]["x_LineItemId"]
    assert ids.is_unique
    again = build_silver(storage, START, END, ["azure"])["azure"]
    assert again["x_LineItemId"].equals(ids)


def test_service_categories_mapped(silver):
    _, frames = silver
    for df in frames.values():
        assert "Other" not in set(df["ServiceCategory"])


def test_parquet_written_and_rerun_idempotent(silver):
    storage, frames = silver
    build_silver(storage, START, END, ["aws"])
    files = storage.list(f"silver/billing_focus/provider=aws/period={PERIOD}")
    assert files == [f"silver/billing_focus/provider=aws/period={PERIOD}/part.parquet"]
    back = read_silver(storage, "aws", PERIOD)
    assert len(back) == ROWS
    assert str(back["ChargePeriodStart"].dt.tz) == "UTC"


def test_lineage_column(silver):
    _, frames = silver
    assert frames["aws"]["x_SourceFile"].iloc[0].startswith(f"bronze/provider=aws/period={PERIOD}/")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Team", "team"),
        ("CostCenter", "cost-center"),
        ("cost-center", "cost-center"),
        (" Environment ", "environment"),
    ],
)
def test_normalise_tag_key(raw, expected):
    assert normalise_tag_key(raw) == expected


def test_azure_bad_values_do_not_crash():
    row = {
        "BillingAccountId": "b", "SubscriptionId": "s", "Date": "09/01/2026", "ChargeType": "Usage",
        "MeterCategory": "Virtual Machines", "MeterSubCategory": "x", "MeterName": "y",
        "ResourceId": "r", "ResourceGroup": "g", "ResourceLocation": "eastus", "Quantity": "1",
        "UnitOfMeasure": "Hours", "CostInBillingCurrency": "not-a-number",
        "EffectiveCostInBillingCurrency": "1.0", "BillingCurrencyCode": "USD", "Tags": "{broken json",
    }
    raw = pd.DataFrame([row])
    df = map_azure(raw, "test.csv")
    assert pd.isna(df["BilledCost"].iloc[0])          # reported later by the DQ step, not a crash
    assert df["Tags"].iloc[0] == "{}"
    assert df["x_Team"].iloc[0] == UNTAGGED


def test_missing_bronze_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_silver(LocalStorage(tmp_path), START, END, ["aws"])


def test_cli(silver, monkeypatch):
    storage, _ = silver
    monkeypatch.setenv("DATA_ROOT", str(storage.root))
    assert set(main(["--start", "2026-09-01", "--end", "2026-09-20"])) == {"aws", "azure"}
