from datetime import date

import pytest

from pipelines.bronze import ingest_to_bronze
from pipelines.generator.generate import main as generate
from pipelines.gold import GOLD_COLUMNS, GRAIN, build_daily_team_cost, main, read_gold
from pipelines.silver import build_silver, read_silver
from pipelines.storage import LocalStorage

START, END = date(2026, 9, 1), date(2026, 9, 20)
PERIOD = "2026-09-01_2026-09-20"
ROWS = 480 * 20 + 400


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    generate(["--days", "20", "--rows", str(ROWS), "--out", str(root / "landing")])
    storage = LocalStorage(root)
    ingest_to_bronze(storage, START, END, ["aws", "azure"])
    build_silver(storage, START, END, ["aws", "azure"])
    return storage, build_daily_team_cost(storage, START, END, ["aws", "azure"])


def test_schema_and_unique_grain(built):
    _, gold = built
    for df in gold.values():
        assert list(df.columns) == GOLD_COLUMNS
        assert not df.duplicated(GRAIN).any()


def test_totals_reconcile_with_silver(built):
    """AC-03 groundwork: Gold must add up to exactly what Silver (and so the raw bill) says."""
    storage, gold = built
    for provider, df in gold.items():
        silver = read_silver(storage, provider, PERIOD)
        assert df["billed_cost"].sum() == pytest.approx(silver["BilledCost"].sum(), abs=1e-4)
        assert df["effective_cost"].sum() == pytest.approx(silver["EffectiveCost"].sum(), abs=1e-4)
        assert df["line_count"].sum() == len(silver)


def test_every_day_and_untagged_bucket_present(built):
    _, gold = built
    df = gold["aws"]
    assert df["usage_date"].nunique() == 20
    assert df["usage_date"].min() == date(2026, 9, 1)
    assert "untagged" in set(df["team"])
    assert set(df["provider"]) == {"aws"}


def test_reconciles_per_filter(built):
    """Spot-check 3 filters, the way AC-03 will be checked in the demo."""
    storage, gold = built
    silver = read_silver(storage, "azure", PERIOD)
    df = gold["azure"]
    filters = [("payments", "Virtual Machines"), ("search", "Storage"), ("ml-platform", "Functions")]
    for team, service in filters:
        g = df[(df.team == team) & (df.service_name == service)]["billed_cost"].sum()
        s = silver[(silver.x_Team == team) & (silver.ServiceName == service)]["BilledCost"].sum()
        assert g == pytest.approx(s, abs=1e-6)


def test_written_and_rerun_idempotent(built):
    storage, gold = built
    build_daily_team_cost(storage, START, END, ["aws"])
    assert storage.list(f"gold/daily_team_cost/provider=aws/period={PERIOD}") == [
        f"gold/daily_team_cost/provider=aws/period={PERIOD}/part.parquet"
    ]
    assert len(read_gold(storage, "daily_team_cost", "aws", PERIOD)) == len(gold["aws"])


def test_cli(built, monkeypatch):
    storage, _ = built
    monkeypatch.setenv("DATA_ROOT", str(storage.root))
    assert set(main(["--start", "2026-09-01", "--end", "2026-09-20"])) == {"aws", "azure"}
