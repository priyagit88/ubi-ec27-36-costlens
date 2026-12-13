"""Answer a policy question from retrieved sections only, with citations, or decline.

Two gates keep unsupported questions out:
1. retrieval: if no section is similar enough to the question, the model isn't asked at all;
2. the model: it must say whether the sections answer the question and which ones it used. The reply is
   forced into a JSON schema, and an answer without a valid source number is treated as declined.
"""

import json
from dataclasses import dataclass

from ai.llm import LLMError, OllamaClient

# Cosine similarity below which nothing in the corpus is about the question. Deliberately low: it only
# drops clearly unrelated questions, the model makes the finer decision.
MIN_SIMILARITY = 0.55
TOP_K = 4
# The wording the assignment asks for (PDF §6.5).
DECLINED = "Not found in the available sources."

SYSTEM = (
    "You answer questions about a company's cloud cost (FinOps) policies.\n"
    "Use ONLY the numbered sources. Do not use general knowledge.\n"
    "If the sources do not state the answer, set covered to false. A source on a related topic that does "
    "not state the answer is not enough.\n"
    "If they do, set covered to true, answer in one to three sentences, and list in `sources` the numbers "
    "of the sources that state the answer."
)

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "covered": {"type": "boolean"},
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["covered", "answer", "sources"],
}


@dataclass(frozen=True)
class Hit:
    doc_id: str
    doc_title: str
    section: str
    content: str
    similarity: float


@dataclass(frozen=True)
class Answer:
    answered: bool
    answer: str
    citations: list[Hit]
    declined_by: str | None = None      # "retrieval" | "model"


def query_text(question: str) -> str:
    return f"search_query: {question}"


def answer_question(llm: OllamaClient, question: str, hits: list[Hit]) -> Answer:
    relevant = [h for h in hits if h.similarity >= MIN_SIMILARITY]
    if not relevant:
        return Answer(False, DECLINED, [], "retrieval")
    sources = "\n\n".join(f"[{i}] {h.doc_title} - {h.section}\n{h.content}"
                          for i, h in enumerate(relevant, 1))
    reply = llm.chat(
        [{"role": "system", "content": SYSTEM},
         {"role": "user", "content": f"Sources:\n{sources}\n\nQuestion: {question}"}],
        format=ANSWER_SCHEMA,
    )
    try:
        data = json.loads(reply.content)
        covered, text, numbers = data["covered"], str(data["answer"]).strip(), list(data["sources"])
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMError("The model's answer wasn't in the expected format") from exc
    cited = [relevant[n - 1] for n in dict.fromkeys(numbers) if isinstance(n, int) and 0 < n <= len(relevant)]
    if not covered or not text or not cited:
        return Answer(False, DECLINED, [], "model")
    return Answer(True, text, cited)
