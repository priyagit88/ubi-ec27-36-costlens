"""S3 storage and the Lambda handler, against moto's in-memory S3 (no AWS account, no network).

The same pipeline code runs on a local folder and on a bucket; these tests prove the S3 adapter behaves
like the local one and that a full run on S3 gives the same numbers as a run on disk.
"""

import io
from datetime import date

import boto3
import pandas as pd
import pytest
from moto import mock_aws

from pipelines import lambda_handler
from pipelines.run_pipeline import run_pipeline
from pipelines.storage import LocalStorage, S3Storage, get_storage

BUCKET = "costlens-test"
START, END = date(2026, 9, 1), date(2026, 9, 20)
ROWS = 480 * 20 + 400


@pytest.fixture
def s3(monkeypatch):
    for name, value in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
                        "AWS_DEFAULT_REGION": "us-east-1"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("PIPELINE_DATABASE_URL", raising=False)
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield client


# --- the adapter --------------------------------------------------------------------------------------

def test_s3_storage_roundtrip_matches_local(s3, tmp_path):
    for storage in (S3Storage(BUCKET, client=s3), LocalStorage(tmp_path)):
        storage.write_bytes("a/b/c.txt", b"hello")
        storage.write_bytes("a2/x.txt", b"other folder")
        assert storage.exists("a/b/c.txt") and not storage.exists("a/b/none.txt")
        assert storage.read_bytes("a/b/c.txt") == b"hello"
        assert storage.list("a") == ["a/b/c.txt"]               # a prefix is a folder: a2/ is not in a/
        assert storage.list("a/") == ["a/b/c.txt"]
        assert storage.list("missing") == []
        storage.delete_key("a/b/none.txt")                       # deleting a missing key is fine
        assert storage.delete_prefix("a") == 1
        assert not storage.exists("a/b/c.txt") and storage.exists("a2/x.txt")


def test_s3_prefix_keeps_keys_relative(s3):
    storage = S3Storage(BUCKET, prefix="/team-x/", client=s3)
    storage.write_bytes("bronze/f.csv", b"1")
    assert s3.list_objects_v2(Bucket=BUCKET)["Contents"][0]["Key"] == "team-x/bronze/f.csv"
    assert storage.list("bronze") == ["bronze/f.csv"]


def test_s3_missing_object_and_bad_keys(s3):
    storage = S3Storage(BUCKET, client=s3)
    with pytest.raises(FileNotFoundError):
        storage.read_bytes("nope.csv")
    for bad in ("../escape", "/abs", ""):
        with pytest.raises(ValueError):
            storage.write_bytes(bad, b"x")
    with pytest.raises(ValueError, match="S3_BUCKET"):
        S3Storage("", client=s3)


def test_delete_prefix_handles_more_than_one_batch(s3):
    storage = S3Storage(BUCKET, client=s3)
    for i in range(1005):
        storage.write_bytes(f"many/{i:04}.txt", b"x")
    assert storage.delete_prefix("many") == 1005
    assert storage.list("many") == []


def test_get_storage_picks_s3_from_the_environment(s3, monkeypatch):
    monkeypatch.setenv("PIPELINE_STORAGE", "s3")
    monkeypatch.setenv("S3_BUCKET", BUCKET)
    monkeypatch.setenv("S3_PREFIX", "p")
    storage = get_storage()
    assert isinstance(storage, S3Storage) and storage.bucket == BUCKET and storage.prefix == "p"
    monkeypatch.setenv("PIPELINE_STORAGE", "ftp")
    with pytest.raises(ValueError, match="local' or 's3"):
        get_storage()


# --- the whole pipeline on S3 -------------------------------------------------------------------------

def _gold_total(storage) -> float:
    keys = [k for k in storage.list("gold/daily_team_cost") if k.endswith(".parquet")]
    frames = [pd.read_parquet(io.BytesIO(storage.read_bytes(k))) for k in keys]
    return round(sum(f["billed_cost"].sum() for f in frames), 4)


def test_full_pipeline_on_s3_matches_a_local_run(s3, tmp_path):
    on_s3 = S3Storage(BUCKET, client=s3)
    on_disk = LocalStorage(tmp_path)
    first = run_pipeline(on_s3, START, END, ["aws", "azure"], generate=True, rows=ROWS)
    local = run_pipeline(on_disk, START, END, ["aws", "azure"], generate=True, rows=ROWS)
    assert first["status"] == local["status"] == "succeeded", first["error"]

    period = f"{START}_{END}"
    for top in ("landing", "bronze", "silver", "gold", "quality/dq_results"):
        assert on_s3.list(top), top
    assert on_s3.exists(f"bronze/provider=aws/period={period}/_manifest.json")
    assert _gold_total(on_s3) == _gold_total(on_disk) > 0

    again = run_pipeline(on_s3, START, END, ["aws", "azure"])           # idempotent on S3 too
    assert again["status"] == "succeeded" and _gold_total(on_s3) == _gold_total(on_disk)
    assert len(on_s3.list(f"silver/billing_focus/provider=aws/period={period}")) == 1


# --- the Lambda handler -------------------------------------------------------------------------------

def _event(*keys: str) -> dict:
    return {"Records": [{"eventSource": "aws:s3", "s3": {"bucket": {"name": BUCKET},
                                                         "object": {"key": k}}} for k in keys]}


def test_keys_that_start_a_run():
    job = lambda_handler.job_for_key
    assert job("landing/aws/aws_cur_2026-09-01_2026-09-20.csv") == \
        {"start": "2026-09-01", "end": "2026-09-20", "providers": "aws"}
    assert job("landing/focus/export.csv.gz") == {"focus_key": "landing/focus/export.csv.gz"}
    assert job("landing/anomaly_labels.csv") is None
    assert job("landing/aws/focus_aws_2024-09-01_2024-09-30.csv") is None     # written by the import
    assert job("bronze/provider=aws/period=x/a.csv") is None
    assert job("env/landing/focus/f.csv", prefix="env") == {"focus_key": "landing/focus/f.csv"}
    assert job("landing/focus/f.csv", prefix="env") is None


def test_events_are_parsed_and_deduplicated():
    key = "landing/focus/my+export.csv"                       # S3 sends keys URL-encoded: + is a space
    assert lambda_handler.jobs_for_event(_event(key, key)) == [{"focus_key": "landing/focus/my export.csv"}]
    direct = {"start": "2026-09-01", "end": "2026-09-20", "providers": "aws"}
    assert lambda_handler.jobs_for_event(direct) == [direct]
    with pytest.raises(ValueError):
        lambda_handler.jobs_for_event({"hello": 1})


def test_handler_runs_the_pipeline_for_an_upload(s3, monkeypatch, tmp_path):
    monkeypatch.setenv("PIPELINE_STORAGE", "s3")
    monkeypatch.setenv("S3_BUCKET", BUCKET)
    monkeypatch.delenv("S3_PREFIX", raising=False)
    storage = S3Storage(BUCKET, client=s3)
    run_pipeline(LocalStorage(tmp_path), START, END, ["aws", "azure"], generate=True, rows=ROWS)
    for key in LocalStorage(tmp_path).list("landing"):           # "upload" the exports to the bucket
        storage.write_bytes(key, LocalStorage(tmp_path).read_bytes(key))

    result = lambda_handler.handler(_event(f"landing/azure/azure_costdetails_{START}_{END}.csv"))
    assert result["ok"] and len(result["runs"]) == 1
    assert result["runs"][0]["providers"] == ["azure"] and result["runs"][0]["status"] == "succeeded"
    assert storage.list(f"gold/daily_team_cost/provider=azure/period={START}_{END}")
    assert lambda_handler.handler(_event("landing/anomaly_labels.csv")) == {"ok": True, "runs": []}


def test_handler_reports_a_failed_run_without_raising(s3, monkeypatch):
    monkeypatch.setenv("PIPELINE_STORAGE", "s3")
    monkeypatch.setenv("S3_BUCKET", BUCKET)
    result = lambda_handler.handler({"start": "2026-09-01", "end": "2026-09-20", "providers": "aws"})
    assert result["ok"] is False and "bronze" in result["runs"][0]["error"]


# --- bucket setup (compose s3-init) -------------------------------------------------------------------

def test_ensure_bucket_is_idempotent(s3):
    from pipelines.s3_setup import ensure_bucket

    assert ensure_bucket(s3, "new-bucket") is True
    assert ensure_bucket(s3, "new-bucket") is False
    assert ensure_bucket(s3, BUCKET) is False


def test_s3_setup_main(s3, monkeypatch):
    from pipelines import s3_setup

    monkeypatch.setenv("S3_BUCKET", "made-by-main")
    assert s3_setup.main() == 0
    assert "made-by-main" in [b["Name"] for b in s3.list_buckets()["Buckets"]]
    monkeypatch.setenv("S3_BUCKET", "")
    assert s3_setup.main() == 1
