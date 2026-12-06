import hashlib
import json
from datetime import date

import pytest

from pipelines.bronze import ingest_to_bronze, main
from pipelines.generator.generate import main as generate
from pipelines.storage import LocalStorage, get_storage

START, END = date(2026, 9, 1), date(2026, 9, 20)
PERIOD = "2026-09-01_2026-09-20"


@pytest.fixture
def storage(tmp_path):
    """A data root with a small generated landing folder (20 days)."""
    generate(["--days", "20", "--rows", str(480 * 20 + 400), "--out", str(tmp_path / "landing")])
    return LocalStorage(tmp_path)


# --- storage --------------------------------------------------------------------------------------

def test_local_storage_roundtrip(tmp_path):
    s = LocalStorage(tmp_path)
    s.write_bytes("a/b/c.txt", b"hello")
    assert s.exists("a/b/c.txt")
    assert s.read_bytes("a/b/c.txt") == b"hello"
    assert s.list("a") == ["a/b/c.txt"]
    assert s.list("missing") == []
    assert s.delete_prefix("a") == 1
    assert not s.exists("a/b/c.txt")


@pytest.mark.parametrize("bad", ["../escape.txt", "/etc/passwd", "a/../../b", ""])
def test_local_storage_rejects_unsafe_keys(tmp_path, bad):
    with pytest.raises(ValueError):
        LocalStorage(tmp_path).write_bytes(bad, b"x")


def test_get_storage_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    assert isinstance(get_storage(), LocalStorage)
    monkeypatch.setenv("PIPELINE_STORAGE", "s3")
    with pytest.raises(ValueError):
        get_storage()


# --- bronze ---------------------------------------------------------------------------------------

def test_bronze_copies_files_unchanged(storage):
    results = ingest_to_bronze(storage, START, END, ["aws", "azure"])
    assert [r.source for r in results] == ["aws", "azure", "usage"]
    for r in results:
        assert storage.read_bytes(r.bronze_key) == storage.read_bytes(r.landing_key)
        assert r.sha256 == hashlib.sha256(storage.read_bytes(r.bronze_key)).hexdigest()
    aws = results[0]
    assert aws.bronze_key == f"bronze/provider=aws/period={PERIOD}/aws_cur_{PERIOD}.csv"
    assert aws.rows == 480 * 20 + 400


def test_bronze_writes_manifest(storage):
    ingest_to_bronze(storage, START, END, ["aws"], include_usage=False)
    manifest = json.loads(storage.read_bytes(f"bronze/provider=aws/period={PERIOD}/_manifest.json"))
    assert manifest["rows"] == 480 * 20 + 400
    assert manifest["source"] == "aws"
    assert "ingested_at" in manifest


def test_bronze_rerun_is_idempotent(storage):
    ingest_to_bronze(storage, START, END, ["aws", "azure"])
    first = {k: storage.read_bytes(k) for k in storage.list("bronze") if not k.endswith(".json")}
    storage.write_bytes(f"bronze/provider=aws/period={PERIOD}/stale_leftover.csv", b"old")
    ingest_to_bronze(storage, START, END, ["aws", "azure"])
    second = {k: storage.read_bytes(k) for k in storage.list("bronze") if not k.endswith(".json")}
    assert first == second                       # same files, same bytes, stale file gone
    assert len(storage.list(f"bronze/provider=aws/period={PERIOD}")) == 2   # csv + manifest


def test_bronze_missing_landing_file(storage):
    with pytest.raises(FileNotFoundError):
        ingest_to_bronze(storage, START, date(2026, 9, 30), ["aws"])


def test_bronze_cli(storage, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(storage.root))
    results = main(["--start", "2026-09-01", "--end", "2026-09-20", "--providers", "aws,azure"])
    assert len(results) == 3
