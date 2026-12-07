"""Logging for the pipeline (decisions.md D-051): JSON lines on stdout, the same shape as the backend's
(backend/app/core/observability.py), so `docker compose logs` reads the same for every service.

    {"time": "...", "level": "INFO", "logger": "pipelines.silver", "message": "aws: 50000 rows -> ...",
     "run_id": "run-20261207-..."}

- The logger name says which stage wrote the line (pipelines.bronze, pipelines.quality, ...).
- While run_pipeline is running, every line carries that run's ID, so the lines of one run can be found
  next to its record in quality/pipeline_runs/<run_id>.json and on the Data health page.
- Level from the LOG_LEVEL environment variable (default INFO), like the backend.

The pipeline image doesn't contain the backend code, so this small formatter is kept here instead of
being imported from the backend.
"""

import json
import logging
import os
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

# The current pipeline run's ID; set by run_pipeline for the duration of a run.
run_id_var: ContextVar[str | None] = ContextVar("pipeline_run_id", default=None)

# Stamp the run ID onto each log record when it is created (not when it is written), the same way the
# backend stamps its request ID, so the ID stays right however late a handler formats the record.
_default_record_factory = logging.getLogRecordFactory()


def _record_with_run_id(*args, **kwargs) -> logging.LogRecord:
    record = _default_record_factory(*args, **kwargs)
    record.run_id = run_id_var.get()
    return record


logging.setLogRecordFactory(_record_with_run_id)

HANDLER_NAME = "costlens-pipeline-json"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        run_id = getattr(record, "run_id", None)
        if run_id:
            line["run_id"] = run_id
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


def setup_logging(level: str | None = None) -> None:
    """Send the pipeline's logs as JSON lines to stdout. Called by every command's main(); safe to call
    twice (replaces only its own handler, so pytest's log capture keeps working)."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.set_name(HANDLER_NAME)
    root = logging.getLogger()
    for old in [h for h in root.handlers if h.get_name() == HANDLER_NAME]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel((level or os.environ.get("LOG_LEVEL", "INFO")).upper())


def get_logger(stage: str) -> logging.Logger:
    """Logger for one pipeline stage, e.g. get_logger("silver") -> "pipelines.silver"."""
    return logging.getLogger(f"pipelines.{stage}")
