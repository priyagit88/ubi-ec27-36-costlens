"""Client for the local language model server, Ollama (decisions.md D-052).

Ollama runs as a Docker Compose service and serves two kinds of model over a small HTTP/JSON API:
- a chat model (default qwen3:1.7b) that can call tools - used by the Optimisation Agent and the chat;
- an embedding model (default nomic-embed-text) that turns text into vectors - used by the policy search.

Only the standard library is used (urllib), so there's no extra dependency and every request is easy to
follow. Every call has a timeout, and every failure becomes an LLMError with a readable message, so the
API can report "AI unavailable" instead of hanging or crashing.
"""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Literal

AIStatus = Literal["up", "no_model", "down"]


class LLMError(Exception):
    """Ollama couldn't be reached, timed out, or answered with an error."""


@dataclass
class ChatReply:
    content: str                                    # the model's text answer (may be empty with tool calls)
    tool_calls: list[dict] = field(default_factory=list)  # [{"name": ..., "arguments": {...}}, ...]
    seconds: float = 0.0                            # time Ollama spent, from its own timing fields


class OllamaClient:
    def __init__(self, base_url: str, chat_model: str, embed_model: str, timeout: float = 120.0,
                 think: bool = False):
        self.base_url = base_url.rstrip("/")
        self.chat_model = chat_model
        self.embed_model = embed_model
        self.timeout = timeout
        # Qwen3's "thinking" mode writes long hidden reasoning first: on a CPU it roughly doubles the time
        # and didn't improve tool use in our test (decisions.md D-052). Models without it ignore the flag.
        self.think = think

    # --- low level ---------------------------------------------------------------------------------------
    def _request(self, method: str, path: str, body: dict | None = None,
                 timeout: float | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:       # Ollama answered, with an error (e.g. unknown model)
            detail = exc.read().decode(errors="replace")[:300]
            raise LLMError(f"Ollama {method} {path} failed with {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:   # not running, unreachable, too slow
            raise LLMError(f"Ollama at {self.base_url} is not reachable: {exc}") from exc

    # --- status --------------------------------------------------------------------------------------------
    def installed_models(self, timeout: float = 2.0) -> list[str]:
        """Names of the models Ollama has downloaded, e.g. ["qwen3:1.7b", "nomic-embed-text:latest"]."""
        return [m["name"] for m in self._request("GET", "/api/tags", timeout=timeout).get("models", [])]

    def status(self, timeout: float = 2.0) -> AIStatus:
        """up = Ollama answers and both models are downloaded; no_model = Ollama answers but a model is
        still missing (e.g. the first download is running); down = Ollama can't be reached."""
        try:
            installed = self.installed_models(timeout=timeout)
        except LLMError:
            return "down"
        ready = all(has_model(installed, m) for m in (self.chat_model, self.embed_model))
        return "up" if ready else "no_model"

    # --- models --------------------------------------------------------------------------------------------
    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             temperature: float = 0.0, format: dict | None = None) -> ChatReply:
        """One chat turn. `tools` uses the OpenAI-style function schema Ollama accepts; the model may answer
        with text, with tool calls, or both. temperature 0 = the same question gives the same answer."""
        body: dict = {"model": self.chat_model, "messages": messages, "stream": False, "think": self.think,
                      "options": {"temperature": temperature}}
        if format:
            body["format"] = format       # a JSON schema the reply must follow
        if tools:
            body["tools"] = tools
        reply = self._request("POST", "/api/chat", body)
        message = reply.get("message", {})
        calls = [{"name": c["function"]["name"], "arguments": c["function"].get("arguments", {})}
                 for c in message.get("tool_calls", []) or []]
        return ChatReply(content=message.get("content", ""), tool_calls=calls,
                         seconds=round(reply.get("total_duration", 0) / 1e9, 2))

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text (nomic-embed-text: 768 numbers each)."""
        reply = self._request("POST", "/api/embed", {"model": self.embed_model, "input": texts})
        vectors = reply.get("embeddings")
        if not vectors or len(vectors) != len(texts):
            raise LLMError(f"Ollama returned {len(vectors or [])} embeddings for {len(texts)} texts")
        return vectors


def has_model(installed: list[str], wanted: str) -> bool:
    """Ollama lists "nomic-embed-text" as "nomic-embed-text:latest"; a name without a tag means :latest."""
    name = wanted if ":" in wanted else f"{wanted}:latest"
    return name in installed
