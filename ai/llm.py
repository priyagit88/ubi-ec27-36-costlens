"""Client for the local language model server, Ollama (decisions.md D-052).

Ollama runs as a Docker Compose service and serves two kinds of model over a small HTTP/JSON API:
- a chat model (default qwen3:1.7b) that can call tools - used by the Optimisation Agent and the chat;
- an embedding model (default nomic-embed-text) that turns text into vectors - used by the policy search.

Only the standard library is used (http.client), so there's no extra dependency and every request is easy to
follow. Every call has a timeout, and every failure becomes an LLMError with a readable message, so the
API can report "AI unavailable" instead of hanging or crashing.
"""

# 2. llm.py: talks to the AI
# It sends messages to Ollama and brings back replies.

# LLMError (a class). Our own error for any AI problem, such as "Ollama is not reachable".

# ChatReply (a class). Holds one AI reply: content (the text), tool_calls (tools the AI asked for) and
#   seconds (time taken).

# Methods of the class OllamaClient
# __init__. Runs when the client is created and saves its settings. It takes base_url (Ollama's address),
#   chat_model (writer), embed_model (finder), timeout (longest wait, 120 seconds by default) and think
#   (long hidden reasoning, off by default to save time). It returns nothing.

# for_one_request. Makes a separate copy of the client for one question, so stopping one user's question
#   does not stop another's. It takes no parameters and returns a new OllamaClient.

# stop. Ends the current AI call by closing the connection. It takes no parameters and returns nothing.

# _request. Sends one message to Ollama and waits for the reply. The other AI methods depend on it. It
#   takes method (GET to read or POST to send), path (which Ollama service, such as /api/chat), body (the
#   data to send) and timeout. It returns Ollama's reply as a dictionary, or raises LLMError.

# installed_models. Asks Ollama which models are downloaded. It takes timeout (2 seconds by default) and
#   returns a list of model names.

# status. Checks whether the AI is ready. It takes timeout and returns one of three words: up (ready),
#   no_model (a model is missing) or down (Ollama can't be reached).

# chat. Sends a conversation to the writer model. It takes messages (the conversation), tools (tools the
#   AI may ask for), temperature (0 keeps answers as consistent as possible) and format (a fixed shape
#   for the reply, if needed). It returns a ChatReply.

# embed. Turns texts into numbers using the finder model. It takes texts, a list of texts, and returns
#   one list of 768 numbers for each text.

# has_model (outside the class). Checks whether one model is downloaded. It takes installed (the list of
#   names) and wanted (the name to find). It returns True or False.

import copy
import http.client
import json
import socket
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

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
        self.stopped = False
        self._connection: http.client.HTTPConnection | None = None

    # --- stopping ----------------------------------------------------------------------------------------
    def for_one_request(self) -> "OllamaClient":
        """A copy with its own stop switch, so stopping one user's question can't stop another's."""
        own = copy.copy(self)
        own.stopped, own._connection = False, None
        return own

    def stop(self) -> None:
        """Called from another thread: give up now. Closing the connection makes Ollama stop working too."""
        self.stopped = True         # set first: a call that is just starting sees it after connecting
        sock = self._connection.sock if self._connection else None
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass                # already closed: nothing left to stop

    # --- low level ---------------------------------------------------------------------------------------
    def _request(self, method: str, path: str, body: dict | None = None,
                 timeout: float | None = None) -> dict:
        if self.stopped:
            raise LLMError("Stopped by the user")
        data = json.dumps(body).encode() if body is not None else None
        url = urlsplit(self.base_url)
        kind = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        connection = kind(url.hostname or "", url.port, timeout=timeout or self.timeout)
        self._connection = connection
        try:
            connection.request(method, f"{url.path}{path}", body=data,
                               headers={"Content-Type": "application/json"})
            if self.stopped:
                raise LLMError("Stopped by the user")
            response = connection.getresponse()     # waits here while the model works
            answer = response.read()
        except (http.client.HTTPException, OSError) as exc:     # stopped, not running, unreachable, too slow
            if self.stopped:
                raise LLMError("Stopped by the user") from exc
            raise LLMError(f"Ollama at {self.base_url} is not reachable: {exc}") from exc
        finally:
            connection.close()
        if response.status >= 400:                  # Ollama answered, with an error (e.g. unknown model)
            detail = answer.decode(errors="replace")[:300]
            raise LLMError(f"Ollama {method} {path} failed with {response.status}: {detail}")
        return json.loads(answer or b"{}")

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
             temperature: float = 0.0, format: dict | None = None, think: bool | None = None) -> ChatReply:
        """One chat turn. `tools` uses the OpenAI-style function schema Ollama accepts; the model may answer
        with text, with tool calls, or both. temperature 0 = the same question gives the same answer.
        `think` overrides the client's setting for this call only."""
        body: dict = {"model": self.chat_model, "messages": messages, "stream": False,
                      "think": self.think if think is None else think,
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
