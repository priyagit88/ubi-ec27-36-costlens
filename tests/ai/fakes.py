"""A stand-in for OllamaClient: scripted chat replies and simple word-count embeddings, no server."""

import json
import zlib

from ai.llm import ChatReply, OllamaClient


def vector(text: str) -> list[float]:
    """Bag of words in 768 slots, so texts sharing words are close. The task prefix is dropped."""
    out = [0.0] * 768
    out[0] = 0.001
    words = text.split(":", 1)[-1] if text.startswith("search_") else text
    for word in words.lower().replace(".", " ").replace("?", " ").split():
        out[zlib.crc32(word.encode()) % 767 + 1] += 1.0
    return out


class FakeLLM(OllamaClient):
    def __init__(self, replies: list[ChatReply] | None = None):
        super().__init__("http://fake", "fake-chat", "fake-embed")
        self.replies = list(replies or [])
        self.requests: list[dict] = []
        self.embedded: list[str] = []

    def chat(self, messages, tools=None, temperature=0.0, format=None, think=None) -> ChatReply:
        self.requests.append({"messages": list(messages), "tools": tools, "format": format, "think": think})
        return self.replies.pop(0)

    def embed(self, texts):
        self.embedded += texts
        return [vector(t) for t in texts]


def says(text: str) -> ChatReply:
    return ChatReply(content=text)


def calls(*names: str) -> ChatReply:
    return ChatReply(content="", tool_calls=[{"name": n, "arguments": {}} for n in names])


def json_reply(covered=True, answer="Yes.", sources=(1,),
               quote="team, environment, cost-center") -> ChatReply:
    return says(json.dumps({"asks": "the question", "quote": quote, "covered": covered, "answer": answer,
                            "sources": list(sources)}))


def check_reply(answers=True) -> ChatReply:
    """The second, narrower call: does the quoted sentence answer the question?"""
    return says(json.dumps({"question_about": "x", "sentence_about": "x", "answers": answers}))
