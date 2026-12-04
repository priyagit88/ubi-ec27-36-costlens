from datetime import date

import pandas as pd

from pipelines.generator.config import GeneratorConfig
from pipelines.generator.generate import main as generate
from pipelines.generator.make_sample import main as make_sample
from pipelines.generator.usage import USAGE_COLUMNS, assign_profiles, build_usage, resizable_resources

CFG = GeneratorConfig(days=20, rows_per_provider=480 * 20 + 400)


def test_only_resizable_resources_get_usage():
    resources = resizable_resources("aws", CFG)
    assert len(resources) == 240                       # 4 resizable categories x 60
    assert {r.service.category for r in resources} == {"compute", "database", "containers", "cache"}
    df = build_usage("aws", CFG)
    assert list(df.columns) == USAGE_COLUMNS
    assert len(df) == 240 * 20


def test_profile_shares():
    counts = pd.Series(assign_profiles("azure", CFG)).value_counts()
    assert counts["idle"] == 24          # 10% of 240
    assert counts["oversized"] == 36     # 15% of 240
    assert counts["healthy"] == 180


def test_usage_matches_profile():
    profiles = assign_profiles("aws", CFG)
    avg_cpu = build_usage("aws", CFG).groupby("resource_id")["cpu_avg_pct"].mean()
    for rid, cpu in avg_cpu.items():
        if profiles[rid] == "idle":
            assert cpu < 6
        elif profiles[rid] == "healthy":
            assert cpu > 30


def test_usage_values_in_range_and_deterministic():
    df = build_usage("aws", CFG)
    assert df["cpu_avg_pct"].between(0, 100).all()
    assert (df["cpu_p95_pct"] >= df["cpu_avg_pct"]).all()
    assert df.equals(build_usage("aws", CFG))


def test_sample_window_contains_spikes(tmp_path):
    full, sample = tmp_path / "landing", tmp_path / "sample"
    generate(["--days", "20", "--rows", str(CFG.rows_per_provider), "--out", str(full)])
    argv = ["--source", str(full), "--dest", str(sample), "--start", "2026-09-15", "--days", "3"]
    written = make_sample(argv)
    assert len(written) == 4             # aws, azure, usage, labels

    aws = pd.read_csv(next(sample.glob("sample_aws_*.csv")))
    dates = pd.to_datetime(aws["lineItem/UsageStartDate"]).dt.date
    assert dates.min() == date(2026, 9, 15) and dates.max() == date(2026, 9, 17)

    usage = pd.read_csv(sample / "sample_resource_usage.csv")
    assert usage["date"].nunique() == 3
    assert len(pd.read_csv(sample / "anomaly_labels.csv")) == 20
