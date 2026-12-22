"""AWS Lambda entry point: run the pipeline when a billing export lands in S3 (assignment 6.8).

The function runs the same code as `python -m pipelines.run_pipeline`, with PIPELINE_STORAGE=s3, so the
bucket holds the same landing/, bronze/, silver/, gold/ and quality/ prefixes as the local data folder.

Triggers it understands:
- S3 ObjectCreated on landing/ (set the bucket notification's prefix to "landing/"):
    landing/focus/<any>.csv[.gz]                    a FOCUS export, any providers: imported, then processed
    landing/<provider>/<name>_<start>_<end>.csv     one provider's export for one period
  Other keys (the answer key, the usage file, files the FOCUS import itself writes) start nothing.
- A direct or scheduled (EventBridge) invocation:
    {"start": "2026-09-01", "end": "2026-11-29", "providers": "aws,azure"}
    {"focus_key": "landing/focus/export.csv.gz"}

Every run is idempotent (each stage replaces its partition), so S3's at-least-once delivery and Lambda's
retries can't duplicate data. Publishing to PostgreSQL happens only if PIPELINE_DATABASE_URL is set.
Credentials come from the function's IAM role, never from code.
"""

import os
import re
from datetime import date
from urllib.parse import unquote_plus

from pipelines.log import get_logger, setup_logging
from pipelines.run_pipeline import run_pipeline
from pipelines.storage import get_storage

log = get_logger("lambda")

PROVIDER_FILE = re.compile(r"^landing/(?P<provider>[a-z0-9]+)/(?P<name>[^/]+)_(?P<start>\d{4}-\d{2}-\d{2})_"
                           r"(?P<end>\d{4}-\d{2}-\d{2})\.csv$")
FOCUS_FILE = re.compile(r"^landing/focus/[^/]+\.csv(\.gz)?$")


def job_for_key(key: str, prefix: str = "") -> dict | None:
    """What an uploaded object asks for, or None when it should start nothing."""
    prefix = prefix.strip("/")
    if prefix:
        if not key.startswith(prefix + "/"):
            return None
        key = key[len(prefix) + 1:]
    if FOCUS_FILE.match(key):
        return {"focus_key": key}
    match = PROVIDER_FILE.match(key)
    if match and not match["name"].startswith("focus_"):     # focus_* are written by the import itself
        return {"start": match["start"], "end": match["end"], "providers": match["provider"]}
    return None


def jobs_for_event(event: dict, prefix: str = "") -> list[dict]:
    if "Records" in event:
        keys = [unquote_plus(r["s3"]["object"]["key"]) for r in event["Records"] if "s3" in r]
        jobs = [job for key in keys if (job := job_for_key(key, prefix))]
    elif "focus_key" in event or "start" in event:
        jobs = [event]
    else:
        raise ValueError("unknown event: expected S3 records, {start, end, providers} or {focus_key}")
    unique = []
    for job in jobs:                       # one upload event can hold the same object twice
        if job not in unique:
            unique.append(job)
    return unique


def _run(storage, job: dict) -> dict:
    if "focus_key" in job:
        record = run_pipeline(storage, None, None, None, focus_file=job["focus_key"])
    else:
        providers = [p.strip() for p in str(job.get("providers", "aws,azure")).split(",") if p.strip()]
        record = run_pipeline(storage, date.fromisoformat(job["start"]), date.fromisoformat(job["end"]),
                              providers)
    return {k: record[k] for k in ("run_id", "status", "period", "providers", "duration_seconds", "error")}


def handler(event: dict, context=None) -> dict:
    setup_logging()
    storage = get_storage()
    jobs = jobs_for_event(event, os.getenv("S3_PREFIX", ""))
    if not jobs:
        log.info("nothing to do for this event")
        return {"ok": True, "runs": []}
    runs = [_run(storage, job) for job in jobs]
    ok = all(r["status"] == "succeeded" for r in runs)
    for r in runs:
        log.info(f"{r['run_id']} {r['status']} {r['period']} {r['providers']}")
    # A failed run is reported, not raised: a data quality failure would fail again on every retry.
    return {"ok": ok, "runs": runs}
