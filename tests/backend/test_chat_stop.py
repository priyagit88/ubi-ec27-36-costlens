"""POST /chat with a caller who gives up, against a real server on a local port (no database or model)."""

import http.client
import threading
import time

import pytest
import uvicorn

from ai.llm import OllamaClient
from app.auth import get_current_user
from app.core.llm import get_llm
from app.db import get_db
from app.main import app
from app.services import policy


@pytest.fixture
def port():
    app.dependency_overrides[get_current_user] = lambda: None
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_llm] = lambda: OllamaClient("http://fake", "m", "e")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    yield server.servers[0].sockets[0].getsockname()[1]
    server.should_exit = True
    thread.join(5)
    app.dependency_overrides.clear()


def test_closing_the_request_stops_the_model(port, monkeypatch):
    working, stopped = threading.Event(), threading.Event()

    def slow_ask(_db, llm, _question, _topic):
        working.set()
        for _ in range(200):            # a model at work, for up to 10 s
            if llm.stopped:
                stopped.set()
                break
            time.sleep(0.05)
        raise RuntimeError("stopped")

    monkeypatch.setattr(policy, "ask", slow_ask)
    caller = http.client.HTTPConnection("127.0.0.1", port)
    caller.request("POST", "/chat", body=b'{"question": "Which tags are mandatory?"}',
                   headers={"Content-Type": "application/json"})
    assert working.wait(5)
    assert not stopped.wait(1.2)        # a caller who waits is not interrupted
    caller.close()
    assert stopped.wait(3)
