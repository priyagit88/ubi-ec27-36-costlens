# ruff: noqa: E501
"""FOCUS import: a real FOCUS export (several providers in one file, literal NULLs, JSON tags) through the
pipeline. Rows imitate the FinOps Foundation's public sample (FOCUS 1.0)."""

import gzip
import json
from datetime import date

import pandas as pd
import pytest

from pipelines.bronze import ingest_to_bronze
from pipelines.focus_import import import_focus_file
from pipelines.gold import build_daily_team_cost
from pipelines.quality import run_quality_checks
from pipelines.run_pipeline import run_pipeline
from pipelines.silver import build_silver, provider_key
from pipelines.storage import LocalStorage

HEADER = ('ProviderName,BilledCost,EffectiveCost,BillingAccountId,SubAccountId,BillingCurrency,ChargeCategory,'
          'ChargeDescription,ChargePeriodStart,ChargePeriodEnd,ConsumedQuantity,ConsumedUnit,RegionId,ResourceId,'
          'ServiceCategory,Id,ServiceName,Tags')
ROWS = [
    'AWS,1.5,1.5,111,222,USD,Usage,desc,2024-09-18 22:00:00,2024-09-18 23:00:00,1,Hours,us-east-1,i-1,Compute,1,'
    'Amazon Elastic Compute Cloud,"{""application"": ""App1"", ""environment"": ""dev"", ""business_unit"": ""PeoriaData""}"',
    'AWS,0,0,111,222,USD,Usage,desc,2024-09-19 01:00:00,2024-09-19 02:00:00,2,GB,us-east-1,i-2,Compute,2,'
    'Amazon Elastic Compute Cloud,NULL',
    'Microsoft,-0.5,-0.5,/b/1,/s/1,USD,Credit,desc,2024-09-05T00:00:00Z,2024-09-06T00:00:00Z,1,Units,eastus,/r/1,Storage,3,'
    'Storage Accounts,"{""env"": ""Production"", "" org"": ""trey"", ""CostCenter"": ""CC-9""}"',
    'Oracle,0.2,0.2,ocid1,ocid2,USD,Usage,desc,2024-09-07 00:00:00,2024-09-08 00:00:00,1,GB,us-ashburn-1,NULL,Storage,NULL,'
    'Block Volume,NULL',
]
PERIOD = date(2024, 9, 1), date(2024, 9, 30)


def _write(tmp_path, rows=ROWS, name="f.csv"):
    path = tmp_path / name
    text = "\n".join([HEADER, *rows]) + "\n"
    if name.endswith(".gz"):
        path.write_bytes(gzip.compress(text.encode()))
    else:
        path.write_text(text, encoding="utf-8")
    return path


def test_provider_names_become_short_keys():
    assert [provider_key(n) for n in ("AWS", "Microsoft", "Google Cloud", "Oracle", "Amazon Web Services")] == \
        ["aws", "azure", "gcp", "oracle", "aws"]
    assert provider_key("Some New Cloud!") == "somenewcloud"


def test_focus_file_flows_through_bronze_silver_quality_gold(tmp_path):
    storage = LocalStorage(tmp_path / "data")
    start, end = PERIOD
    summary = import_focus_file(storage, str(_write(tmp_path)), start, end)
    assert summary["rows"] == {"aws": 2, "azure": 1, "oracle": 1}
    providers = summary["providers"]

    ingest_to_bronze(storage, start, end, providers, include_usage=False)
    silver = build_silver(storage, start, end, providers)

    aws = silver["aws"]
    assert len(aws) == 2 and aws["ProviderName"].tolist() == ["AWS", "AWS"]
    tagged = aws.iloc[0]
    assert (tagged.x_Team, tagged.x_Environment, tagged.x_CostCenter) == ("PeoriaData", "dev", "App1")
    assert aws.iloc[1].x_Team == "untagged"                          # NULL tags
    assert aws["x_LineItemId"].tolist() == ["aws-1", "aws-2"]
    assert pd.api.types.is_float_dtype(aws["BilledCost"])

    azure = silver["azure"].iloc[0]
    # "env" -> environment ("Production" -> "prod"), " org" -> team, CostCenter -> cost centre
    assert (azure.x_Environment, azure.x_Team, azure.x_CostCenter) == ("prod", "trey", "CC-9")
    assert azure.ChargePeriodStart == pd.Timestamp("2024-09-05", tz="UTC")   # ISO 8601 with Z

    oracle = silver["oracle"].iloc[0]
    assert oracle.x_LineItemId.startswith("oracle-h")                # no Id: a stable hash instead
    assert oracle.ResourceId == ""

    results = run_quality_checks(storage, start, end, providers)
    assert not [r for r in results if r.status == "fail"]
    gold = build_daily_team_cost(storage, start, end, providers)
    assert set(gold["azure"]["provider"]) == {"azure"}               # partition key, not "microsoft"
    assert round(sum(g["billed_cost"].sum() for g in gold.values()), 6) == 1.2


def test_period_from_file_and_rows_outside_an_explicit_period_are_dropped(tmp_path):
    storage = LocalStorage(tmp_path / "data")
    summary = import_focus_file(storage, str(_write(tmp_path)))
    assert (summary["start"], summary["end"]) == ("2024-09-01", "2024-09-19")

    summary = import_focus_file(storage, str(_write(tmp_path)), date(2024, 9, 10), date(2024, 9, 30))
    assert summary["rows"] == {"aws": 2} and summary["dropped_outside_period"] == 2


def test_gzip_and_storage_keys_are_accepted(tmp_path):
    storage = LocalStorage(tmp_path / "data")
    gz = _write(tmp_path, name="f.csv.gz")
    assert import_focus_file(storage, str(gz), *PERIOD)["rows"]["aws"] == 2

    storage.write_bytes("landing/focus/upload.csv.gz", gz.read_bytes())
    assert import_focus_file(storage, "landing/focus/upload.csv.gz", *PERIOD)["rows"]["oracle"] == 1


def test_reimport_replaces_only_the_same_period(tmp_path):
    storage = LocalStorage(tmp_path / "data")
    storage.write_bytes("landing/aws/aws_cur_2026-09-01_2026-11-29.csv", b"synthetic")
    import_focus_file(storage, str(_write(tmp_path)), *PERIOD)
    import_focus_file(storage, str(_write(tmp_path)), *PERIOD)
    assert storage.list("landing/aws") == ["landing/aws/aws_cur_2026-09-01_2026-11-29.csv",
                                           "landing/aws/focus_aws_2024-09-01_2024-09-30.csv"]


def test_run_pipeline_reads_period_and_providers_from_the_file(tmp_path, monkeypatch):
    monkeypatch.delenv("PIPELINE_DATABASE_URL", raising=False)
    storage = LocalStorage(tmp_path / "data")
    storage.write_bytes("landing/anomaly_labels.csv", b"synthetic answer key")
    record = run_pipeline(storage, None, None, None, focus_file=str(_write(tmp_path)))
    assert record["status"] == "succeeded", record["error"]
    assert record["period"] == "2024-09-01_2024-09-19"
    assert record["providers"] == ["aws", "azure", "oracle"]
    stages = {s["name"]: s for s in record["stages"]}
    assert stages["evaluate"]["status"] == "skipped"                 # no answer key for real data
    assert "usage" not in stages["bronze"]["summary"]["rows"]
    saved = json.loads(storage.read_bytes(f"quality/pipeline_runs/{record['run_id']}.json"))
    assert saved["period"] == record["period"]


def test_not_a_focus_file_is_refused(tmp_path):
    csv = tmp_path / "x.csv"
    csv.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="FOCUS"):
        import_focus_file(LocalStorage(tmp_path / "d"), str(csv))


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        import_focus_file(LocalStorage(tmp_path / "d"), str(tmp_path / "nope.csv"))
