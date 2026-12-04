import json
from datetime import date

import pandas as pd
import pytest

from pipelines.generator.azure_export import to_azure_rows
from pipelines.generator.charges import build_charge_lines
from pipelines.generator.config import GeneratorConfig
from pipelines.generator.generate import main
from pipelines.generator.injection import (
    apply_anomalies,
    plan_anomalies,
    prepare_lines,
    untagged_resource_ids,
)

# 20 days: enough for the 14-day baseline + a 3-day spike, small enough to be fast.
CFG = GeneratorConfig(days=20, rows_per_provider=480 * 20 + 400)


@pytest.mark.parametrize("provider", ["aws", "azure"])
def test_ten_anomalies_with_agreed_size_and_timing(provider):
    planned = plan_anomalies(provider, CFG)
    assert len(planned) == 10
    for a in planned:
        assert 3.0 <= a.multiplier <= 6.0
        assert 1 <= (a.end_date - a.start_date).days + 1 <= 3
        assert a.start_date >= date(2026, 9, 15)          # after the 14-day baseline
        assert a.end_date <= CFG.end_date


def test_anomalies_are_in_distinct_groups_and_tagged():
    planned = plan_anomalies("aws", CFG)
    groups = {(a.resource.team, a.resource.environment, a.resource.service.category) for a in planned}
    assert len(groups) == 10
    untagged = untagged_resource_ids("aws", CFG)
    assert not any(a.resource.resource_id in untagged for a in planned)


def test_planning_is_deterministic():
    assert plan_anomalies("azure", CFG) == plan_anomalies("azure", CFG)


def test_too_short_period_rejected():
    with pytest.raises(ValueError):
        plan_anomalies("aws", GeneratorConfig(days=10, rows_per_provider=5000))


def test_zero_anomalies_allowed_on_short_period():
    assert plan_anomalies("aws", GeneratorConfig(days=3, anomalies_per_provider=0)) == []


def test_spike_multiplies_cost_only_inside_window():
    base = build_charge_lines("aws", CFG)
    planned = plan_anomalies("aws", CFG)
    spiked = apply_anomalies(base, planned)
    target = planned[0]
    for before, after in zip(base, spiked, strict=True):
        same_resource = before.resource.resource_id == target.resource.resource_id
        if same_resource and target.covers(before.day):
            assert after.billed_cost == pytest.approx(before.billed_cost * target.multiplier, rel=1e-5)
        elif not any(a.resource.resource_id == before.resource.resource_id and a.covers(before.day)
                     for a in planned):
            assert after == before


def test_about_five_percent_untagged():
    ids = untagged_resource_ids("aws", CFG)
    assert len(ids) == 24                                 # 5% of 480 resources
    lines, untagged = prepare_lines("aws", CFG)
    share = sum(1 for line in lines if line.resource.resource_id in untagged) / len(lines)
    assert 0.03 < share < 0.07


def test_untagged_rows_have_empty_tags_in_azure():
    lines, untagged = prepare_lines("azure", CFG)
    df = to_azure_rows(lines, "sub", untagged)
    empty = df["Tags"].map(json.loads).map(len) == 0
    assert empty.sum() == sum(1 for line in lines if line.resource.resource_id in untagged)


def test_cli_writes_labels_file(tmp_path):
    main(["--days", "20", "--rows", str(CFG.rows_per_provider), "--out", str(tmp_path)])
    labels = pd.read_csv(tmp_path / "anomaly_labels.csv")
    assert len(labels) == 20                              # 10 per provider
    assert set(labels["provider"]) == {"aws", "azure"}
    aws = pd.read_csv(next((tmp_path / "aws").glob("*.csv")), keep_default_na=False)
    assert (aws["resourceTags/user:team"] == "").any()
