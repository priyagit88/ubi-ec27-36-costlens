import json
from datetime import date

import pandas as pd

from pipelines.generator.aws_export import to_aws_rows
from pipelines.generator.azure_export import AZURE_COLUMNS, to_azure_rows
from pipelines.generator.catalog import COST_CENTERS, PROVIDERS
from pipelines.generator.charges import build_charge_lines
from pipelines.generator.config import GeneratorConfig
from pipelines.generator.generate import main

SMALL = GeneratorConfig(seed=42, start_date=date(2026, 9, 1), days=3, rows_per_provider=1_500)


def _azure_small() -> pd.DataFrame:
    return to_azure_rows(build_charge_lines("azure", SMALL), PROVIDERS["azure"].account_id)


def test_azure_frame_has_its_own_columns():
    df = _azure_small()
    assert list(df.columns) == AZURE_COLUMNS
    assert len(df) == 1_500
    assert df["CostInBillingCurrency"].notna().all()


def test_azure_dates_are_us_format():
    df = _azure_small()
    parsed = pd.to_datetime(df["Date"], format="%m/%d/%Y")
    assert parsed.min() == pd.Timestamp("2026-09-01")
    assert parsed.max() == pd.Timestamp("2026-09-03")


def test_azure_tags_are_json_with_three_keys():
    tags = json.loads(_azure_small()["Tags"].iloc[0])
    assert set(tags) == {"Team", "Environment", "CostCenter"}
    assert tags["CostCenter"] == COST_CENTERS[tags["Team"]]


def test_aws_rows_carry_cost_center_tag():
    df = to_aws_rows(build_charge_lines("aws", SMALL), PROVIDERS["aws"].account_id)
    expected = df["resourceTags/user:team"].map(COST_CENTERS)
    assert (df["resourceTags/user:cost-center"] == expected).all()


def test_providers_have_different_schemas_and_independent_data():
    aws = to_aws_rows(build_charge_lines("aws", SMALL), "000000000001")
    azure = _azure_small()
    assert not set(aws.columns) & set(azure.columns)        # no shared column names at all
    assert aws["lineItem/UnblendedCost"].sum() != azure["CostInBillingCurrency"].sum()


def test_cost_centers_one_per_team():
    assert len(set(COST_CENTERS.values())) == len(COST_CENTERS) == 6


def test_cli_writes_both_providers(tmp_path):
    paths = main(["--days", "3", "--rows", "1500", "--anomalies", "0", "--out", str(tmp_path)])
    assert [p.parent.name for p in paths] == ["aws", "azure"]
    assert all(len(pd.read_csv(p)) == 1_500 for p in paths)
