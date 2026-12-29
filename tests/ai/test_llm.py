"""The Ollama client (ai/llm.py, decisions.md D-052), tested against a tiny fake Ollama server on a local
port, so the real HTTP code runs without downloading a model."""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from ai.llm import LLMError, OllamaClient, has_model


class FakeOllama(BaseHTTPRequestHandler):
    """Answers like Ollama: /api/tags, /api/chat, /api/embed. `answers` maps a path to (status, body)."""
    answers: dict = {}
    requests: list = []

    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        FakeOllama.requests.append((self.command, self.path, body))
        status, payload = FakeOllama.answers.get(self.path, (404, {"error": "not found"}))
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _reply

    def log_message(self, *args):  # keep test output quiet
        pass


@pytest.fixture
def server():
    FakeOllama.answers, FakeOllama.requests = {}, []
    httpd = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def client(url: str) -> OllamaClient:
    return OllamaClient(url, "qwen3:1.7b", "nomic-embed-text", timeout=5)


TAGS_BOTH = {"models": [{"name": "qwen3:1.7b"}, {"name": "nomic-embed-text:latest"}]}


def test_status_up_when_both_models_are_downloaded(server):
    FakeOllama.answers["/api/tags"] = (200, TAGS_BOTH)
    assert client(server).status() == "up"


def test_status_no_model_while_a_model_is_missing(server):
    FakeOllama.answers["/api/tags"] = (200, {"models": [{"name": "nomic-embed-text:latest"}]})
    assert client(server).status() == "no_model"


def test_status_down_when_ollama_is_not_running():
    # Nothing listens on this port: connection refused, reported as "down" instead of an exception.
    assert client("http://127.0.0.1:9").status(timeout=1) == "down"


def test_model_names_without_a_tag_mean_latest():
    assert has_model(["nomic-embed-text:latest"], "nomic-embed-text")
    assert not has_model(["qwen2.5:3b"], "qwen3:1.7b")


def test_chat_sends_the_model_messages_and_tools_and_reads_tool_calls(server):
    FakeOllama.answers["/api/chat"] = (200, {
        "message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "get_anomaly", "arguments": {"anomaly_id": "a-1"}}}]},
        "total_duration": 2_500_000_000,
    })
    tools = [{"type": "function", "function": {"name": "get_anomaly", "parameters": {"type": "object"}}}]
    reply = client(server).chat([{"role": "user", "content": "explain a-1"}], tools=tools)

    assert reply.tool_calls == [{"name": "get_anomaly", "arguments": {"anomaly_id": "a-1"}}]
    assert reply.seconds == 2.5
    method, path, body = FakeOllama.requests[-1]
    assert (method, path) == ("POST", "/api/chat")
    assert body["model"] == "qwen3:1.7b" and body["stream"] is False and body["tools"] == tools
    assert body["options"]["temperature"] == 0.0     # same question -> same answer
    assert body["think"] is False                    # Qwen3 "thinking" mode off by default


def test_thinking_can_be_switched_on(server):
    FakeOllama.answers["/api/chat"] = (200, {"message": {"content": "ok"}, "total_duration": 0})
    OllamaClient(server, "qwen3:1.7b", "nomic-embed-text", timeout=5, think=True).chat(
        [{"role": "user", "content": "hi"}])
    assert FakeOllama.requests[-1][2]["think"] is True


def test_thinking_can_be_switched_on_for_one_call(server):
    FakeOllama.answers["/api/chat"] = (200, {"message": {"content": "ok"}, "total_duration": 0})
    llm = client(server)
    llm.chat([{"role": "user", "content": "hi"}], think=True)
    assert FakeOllama.requests[-1][2]["think"] is True
    llm.chat([{"role": "user", "content": "hi"}])
    assert FakeOllama.requests[-1][2]["think"] is False


def test_chat_without_tools_returns_text(server):
    FakeOllama.answers["/api/chat"] = (200, {"message": {"content": "Hello"}, "total_duration": 0})
    reply = client(server).chat([{"role": "user", "content": "hi"}])
    assert (reply.content, reply.tool_calls) == ("Hello", [])
    assert "tools" not in FakeOllama.requests[-1][2]


def test_embed_returns_one_vector_per_text(server):
    FakeOllama.answers["/api/embed"] = (200, {"embeddings": [[0.1, 0.2], [0.3, 0.4]]})
    assert client(server).embed(["a", "b"]) == [[0.1, 0.2], [0.3, 0.4]]
    assert FakeOllama.requests[-1][2] == {"model": "nomic-embed-text", "input": ["a", "b"]}


def test_embed_with_a_wrong_number_of_vectors_is_an_error(server):
    FakeOllama.answers["/api/embed"] = (200, {"embeddings": [[0.1]]})
    with pytest.raises(LLMError, match="1 embeddings for 2 texts"):
        client(server).embed(["a", "b"])


def test_ollama_error_answers_become_readable_errors(server):
    FakeOllama.answers["/api/chat"] = (404, {"error": "model 'qwen2.5:1.5b' not found"})
    with pytest.raises(LLMError, match="failed with 404.*not found"):
        client(server).chat([{"role": "user", "content": "hi"}])


def test_unreachable_ollama_is_a_readable_error():
    with pytest.raises(LLMError, match="not reachable"):
        OllamaClient("http://127.0.0.1:9", "m", "e", timeout=1).chat([{"role": "user", "content": "hi"}])


@pytest.fixture
def slow_server():
    """Accepts a request and never answers; `closed` is set when the client hangs up."""
    listener = socket.create_server(("127.0.0.1", 0))
    asked, closed = threading.Event(), threading.Event()

    def serve():
        connection, _ = listener.accept()
        with connection:
            connection.recv(65536)
            asked.set()
            while connection.recv(65536):
                pass
            closed.set()

    threading.Thread(target=serve, daemon=True).start()
    yield f"http://127.0.0.1:{listener.getsockname()[1]}", asked, closed
    listener.close()


def test_stop_ends_a_running_call_and_hangs_up_on_ollama(slow_server):
    url, asked, closed = slow_server
    llm = OllamaClient(url, "m", "e", timeout=30).for_one_request()
    threading.Thread(target=lambda: (asked.wait(5), llm.stop()), daemon=True).start()
    started = time.monotonic()
    with pytest.raises(LLMError, match="Stopped by the user"):
        llm.chat([{"role": "user", "content": "hi"}])
    assert time.monotonic() - started < 5       # not the 30 s timeout
    assert closed.wait(5)                       # Ollama sees the closed connection and stops too


def test_a_stopped_request_starts_no_new_call_and_leaves_others_alone(server):
    FakeOllama.answers["/api/embed"] = (200, {"embeddings": [[0.1]]})
    shared = client(server)
    mine, other = shared.for_one_request(), shared.for_one_request()
    mine.stop()
    with pytest.raises(LLMError, match="Stopped by the user"):
        mine.embed(["a"])
    assert FakeOllama.requests == []
    assert other.embed(["a"]) == shared.embed(["a"]) == [[0.1]]
