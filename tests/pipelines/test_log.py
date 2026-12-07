"""Pipeline logging (pipelines/log.py, decisions.md D-051): JSON lines like the backend's, run ID on
every line of a run, levels that match what happened."""

import json
import logging
import sys

from pipelines.log import JsonFormatter, get_logger, run_id_var, setup_logging
from pipelines.run_pipeline import run_pipeline
from pipelines.storage import LocalStorage
from tests.pipelines.test_run_pipeline import END, PROVIDERS, START


def _format(record: logging.LogRecord) -> dict:
    return json.loads(JsonFormatter().format(record))


def test_json_line_has_time_level_stage_and_message():
    record = get_logger("silver").makeRecord("pipelines.silver", logging.INFO, __file__, 1,
                                             "aws: %s rows", (50000,), None)
    line = _format(record)
    assert line["level"] == "INFO"
    assert line["logger"] == "pipelines.silver"
    assert line["message"] == "aws: 50000 rows"
    assert line["time"].endswith("+00:00")
    assert "run_id" not in line                     # outside a run there is no run ID


def test_run_id_is_stamped_when_the_line_is_created():
    token = run_id_var.set("run-test-1")
    try:
        record = logging.getLogger("pipelines.gold").makeRecord(
            "pipelines.gold", logging.INFO, __file__, 1, "inside", (), None)
    finally:
        run_id_var.reset(token)
    # Formatted after the run ended: the ID is still the one from when the line was written.
    assert _format(record)["run_id"] == "run-test-1"


def test_exceptions_are_included():
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.getLogger("pipelines.run").makeRecord(
            "pipelines.run", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    assert "ValueError: boom" in _format(record)["exception"]


def test_setup_logging_writes_json_to_stdout_and_is_safe_twice(capsys, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "warning")
    setup_logging()
    setup_logging()                                  # replaces its own handler, so no double lines
    get_logger("bronze").info("hidden at WARNING")
    get_logger("bronze").warning("shown")
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    assert [(x["level"], x["message"]) for x in lines] == [("WARNING", "shown")]
    setup_logging("INFO")                            # back to the default for the other tests


def test_every_line_of_a_run_carries_its_run_id(tmp_path, caplog):
    with caplog.at_level(logging.INFO):
        record = run_pipeline(LocalStorage(tmp_path), START, END, PROVIDERS)   # no landing files -> fails
    lines = [r for r in caplog.records if r.name.startswith("pipelines.")]
    assert lines, "the run logged nothing"
    assert {r.run_id for r in lines} == {record["run_id"]}
    failed = next(r for r in lines if r.getMessage().startswith("bronze failed"))
    assert failed.levelno == logging.ERROR
