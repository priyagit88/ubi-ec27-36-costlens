from datetime import date

import pandas as pd
import pytest

from pipelines.generator.aws_export import AWS_COLUMNS, to_aws_rows
from pipelines.generator.charges import build_charge_lines
from pipelines.generator.config import GeneratorConfig
from pipelines.generator.generate import main

# A small config keeps tests fast: 480 resources x 3 days = 1,440 primary lines.
SMALL = GeneratorConfig(seed=42, start_date=date(2026, 9, 1), days=3, rows_per_provider=1_500)


def test_default_config_gives_exactly_50000_rows():
    lines = build_charge_lines("aws", GeneratorConfig())
    assert len(lines) == 50_000


def test_exact_row_count_and_unique_ids_small():
    lines = build_charge_lines("aws", SMALL)
    assert len(lines) == 1_500
    assert len({line.line_id for line in lines}) == 1_500
    assert sum(1 for line in lines if line.charge_type != "Usage") == 60   # 1,500 - 1,440


def test_too_few_rows_is_rejected():
    with pytest.raises(ValueError):
        build_charge_lines("aws", GeneratorConfig(days=3, rows_per_provider=100))


def test_charges_are_deterministic():
    assert build_charge_lines("aws", SMALL) == build_charge_lines("aws", SMALL)


def test_costs_positive_and_discount_never_increases_cost():
    for line in build_charge_lines("aws", SMALL):
        assert line.billed_cost > 0
        assert 0 < line.effective_cost <= line.billed_cost


def test_aws_frame_has_cur_style_columns():
    df = to_aws_rows(build_charge_lines("aws", SMALL), "000000000001")
    assert list(df.columns) == AWS_COLUMNS
    assert len(df) == 1_500
    assert df["lineItem/UnblendedCost"].notna().all()
    assert (pd.to_datetime(df["lineItem/UsageStartDate"]) < pd.to_datetime(df["lineItem/UsageEndDate"])).all()


def test_cli_writes_csv(tmp_path):
    # 3 days is too short to plant spikes (they need a 14-day baseline), so --anomalies 0
    argv = ["--days", "3", "--rows", "1500", "--anomalies", "0", "--providers", "aws", "--out", str(tmp_path)]
    [path] = main(argv)
    assert path.exists()
    assert len(pd.read_csv(path)) == 1_500
