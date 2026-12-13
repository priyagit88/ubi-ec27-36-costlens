"""Publish stage on a real PostgreSQL (decisions.md D-038). Needs TEST_DATABASE_URL (throw-away DB)."""

import json
import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text

import pipelines.publish as publish_module
from pipelines.gold import read_gold
from pipelines.publish import main, publish
from pipelines.run_pipeline import run_pipeline
from pipelines.silver import read_silver
from pipelines.storage import LocalStorage

TEST_URL = os.getenv("TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"

START = date(2026, 9, 1)
DAYS = 30
END = START + timedelta(days=DAYS - 1)
PERIOD = f"{START}_{END}"
PROVIDERS = ["aws", "azure"]


def test_cli_needs_a_database_url(monkeypatch):
    monkeypatch.delenv("PIPELINE_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="PIPELINE_DATABASE_URL"):
        main([])


needs_db = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    storage = LocalStorage(tmp_path_factory.mktemp("data"))
    engine = create_engine(TEST_URL)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PIPELINE_DATABASE_URL", TEST_URL)
        first = run_pipeline(storage, START, END, PROVIDERS, generate=True, rows=480 * DAYS + 500)
        second = run_pipeline(storage, START, END, PROVIDERS)
    yield storage, engine, first, second
    engine.dispose()
    command.downgrade(cfg, "base")


def scalar(engine, sql: str, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar_one()


def gold_totals(storage, table: str, column: str) -> dict[str, tuple[int, float]]:
    out = {}
    for p in PROVIDERS:
        df = read_gold(storage, table, p, PERIOD)
        out[p] = (len(df), round(float(df[column].sum()), 4))
    return out


def db_totals(engine, table: str, column: str) -> dict[str, tuple[int, float]]:
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT provider, count(*), sum({column}) FROM {table} GROUP BY provider"))
        return {p: (n, round(float(total), 4)) for p, n, total in rows}


@needs_db
def test_publish_stage_succeeds(published):
    _, _, first, second = published
    for record in (first, second):
        publish = next(s for s in record["stages"] if s["name"] == "publish")
        assert publish["status"] == "succeeded"
        assert publish["summary"]["dq_results"] == 16


@needs_db
def test_database_reconciles_with_gold(published):
    # The dashboard reads Postgres, so its numbers must equal the pipeline's Gold files exactly.
    storage, engine, _, _ = published
    assert db_totals(engine, "daily_team_cost", "billed_cost") == gold_totals(storage, "daily_team_cost",
                                                                               "billed_cost")
    assert db_totals(engine, "daily_team_cost", "effective_cost") == gold_totals(storage, "daily_team_cost",
                                                                                  "effective_cost")
    assert db_totals(engine, "cost_anomalies", "actual_cost") == gold_totals(storage, "cost_anomalies",
                                                                              "actual_cost")
    assert scalar(engine, "SELECT count(DISTINCT period) FROM daily_team_cost") == 1


@needs_db
def test_rerun_does_not_duplicate_and_keeps_run_history(published):
    _, engine, first, second = published
    # Same rows loaded both times; publish loads the run history written so far (0 records, then 1).
    assert first["stages"][-1]["summary"] == second["stages"][-1]["summary"] | {"pipeline_runs": 0}
    assert scalar(engine, "SELECT count(*) FROM dq_results") == 16
    # Both runs are in the history, with their final status and stage list.
    for record in (first, second):          # first run has a "generate" stage, the second doesn't
        stored = scalar(engine, "SELECT count(*) FROM pipeline_runs WHERE run_id = :id "
                                "AND status = 'succeeded' AND jsonb_array_length(stages) = :n",
                        id=record["run_id"], n=len(record["stages"]))
        assert stored == 1


@needs_db
def test_republish_keeps_the_review_status(published):
    # A user acknowledges an anomaly in the app; publishing again must refresh numbers, not the status.
    storage, engine, _, _ = published
    with engine.begin() as conn:
        anomaly_id = conn.execute(text("SELECT anomaly_id FROM cost_anomalies LIMIT 1")).scalar_one()
        conn.execute(text("UPDATE cost_anomalies SET status = 'acknowledged', note = 'known batch job', "
                          "actual_cost = 0 WHERE anomaly_id = :id"), {"id": anomaly_id})
    publish(storage, engine, START, END, PROVIDERS)
    row = scalar_row(engine, "SELECT status, note, actual_cost FROM cost_anomalies WHERE anomaly_id = :id",
                     id=anomaly_id)
    assert (row.status, row.note) == ("acknowledged", "known batch job")
    assert row.actual_cost > 0                         # the number came back from Gold
    assert db_totals(engine, "cost_anomalies", "actual_cost") == gold_totals(storage, "cost_anomalies",
                                                                              "actual_cost")


def scalar_row(engine, sql: str, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).one()


@needs_db
def test_failed_publish_leaves_previous_data_untouched(published, monkeypatch):
    storage, engine, _, _ = published
    before = db_totals(engine, "daily_team_cost", "billed_cost")
    real_read_gold = publish_module.read_gold

    def broken_for_azure(storage, table, provider, period):
        if provider == "azure":
            raise OSError("disk error while reading azure")
        return real_read_gold(storage, table, provider, period)

    # AWS rows are deleted and re-inserted first, then azure fails: the whole transaction must roll back.
    monkeypatch.setattr(publish_module, "read_gold", broken_for_azure)
    with pytest.raises(OSError):
        publish(storage, engine, START, END, PROVIDERS)
    assert db_totals(engine, "daily_team_cost", "billed_cost") == before


@needs_db
def test_cli(published, monkeypatch, capsys):
    storage, engine, _, _ = published
    monkeypatch.setenv("PIPELINE_DATABASE_URL", TEST_URL)
    monkeypatch.setenv("DATA_ROOT", str(storage.root))
    loaded = main(["--start", str(START), "--end", str(END)])
    assert loaded["daily_team_cost"] == scalar(engine, "SELECT count(*) FROM daily_team_cost")
    # Logged as a JSON line by the "pipelines.publish" logger (pipelines/log.py).
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["logger"] == "pipelines.publish" and line["message"].startswith("loaded")
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(text("pipeline_runs"))).scalar_one() == 2


def silver_totals(storage) -> dict[str, tuple[int, float]]:
    out = {}
    for p in PROVIDERS:
        df = read_silver(storage, p, PERIOD)
        out[p] = (len(df), round(float(df["BilledCost"].sum()), 4))
    return out


@needs_db
def test_billing_focus_reconciles_with_silver(published):
    # Every Silver line item is in Postgres once (re-runs replace, never add), with the same billed cost.
    storage, engine, first, _ = published
    assert db_totals(engine, "billing_focus", "billed_cost") == silver_totals(storage)
    publish_summary = next(s for s in first["stages"] if s["name"] == "publish")["summary"]
    assert publish_summary["billing_focus"] == sum(n for n, _ in silver_totals(storage).values())
    # Silver line items add up to the Gold daily table (same money, two levels of detail).
    # (Gold rounds each daily row to 6 decimals, so allow a cent of rounding.)
    line_items = scalar(engine, "SELECT sum(billed_cost) FROM billing_focus")
    assert abs(line_items - scalar(engine, "SELECT sum(billed_cost) FROM daily_team_cost")) < 0.01


@needs_db
def test_billing_focus_columns_and_tags(published):
    storage, engine, _, _ = published
    silver = read_silver(storage, "aws", PERIOD).iloc[0]
    row = scalar_row(engine, "SELECT * FROM billing_focus WHERE provider = 'aws' AND line_item_id = :id",
                     id=silver["x_LineItemId"])
    assert (row.service_name, row.resource_id, row.x_team) == (silver["ServiceName"], silver["ResourceId"],
                                                              silver["x_Team"])
    assert row.charge_period_start == silver["ChargePeriodStart"].to_pydatetime()
    assert row.tags == json.loads(silver["Tags"])                  # stored as real JSON ...
    tagged_env = scalar(engine, "SELECT count(*) FROM billing_focus WHERE tags->>'environment' = 'prod'")
    assert tagged_env > 0                                          # ... so it can be queried


@needs_db
def test_usage_metrics_are_loaded_once_per_resource_and_day(published):
    _, engine, _, _ = published
    rows = scalar(engine, "SELECT count(*) FROM resource_usage")
    distinct = scalar(engine,
                      "SELECT count(DISTINCT (provider, resource_id, usage_date)) FROM resource_usage")
    assert rows == distinct > 0          # the second run replaced the rows, it did not add to them
