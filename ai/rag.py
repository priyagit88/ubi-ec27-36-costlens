"""Answer a policy question from retrieved sections only, with citations, or decline.

Three gates keep unsupported questions out:
1. retrieval: if no section is similar enough to the question, the model isn't asked at all;
2. the model: it must say whether the sections answer the question, quote the sentence that does and name
   its source. The reply is forced into a JSON schema, and an answer without a valid source number, or
   with a quote that isn't in a section, is treated as declined;
3. a second look: unless it is a yes/no question, the model checks that the quote answers what was asked.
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
    "Fill the fields in order:\n"
    "- asks: what exactly the question wants to know, in a few words.\n"
    "- quote: the one sentence from the sources that states exactly that, copied word for word, or an "
    "empty string if no sentence does.\n"
    "- covered: true only if the quote states what `asks` names. A sentence about a different action, "
    "number or condition on the same topic is not enough.\n"
    "- answer: if covered, one to three sentences from the sources; otherwise an empty string.\n"
    "- sources: the numbers of the sources that state the answer."
)

# Field order matters: the small model writes `asks` and `quote` before it decides `covered`, which makes
# it compare the question with the rule instead of matching on topic alone.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "asks": {"type": "string"},
        "quote": {"type": "string"},
        "covered": {"type": "boolean"},
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["asks", "quote", "covered", "answer", "sources"],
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
    declined_by: str | None = None      # "retrieval" | "model" | "check"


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
        quote = str(data.get("quote", ""))
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMError("The model's answer wasn't in the expected format") from exc
    cited = [relevant[n - 1] for n in dict.fromkeys(numbers) if isinstance(n, int) and 0 < n <= len(relevant)]
    if not covered or not text or not cited or not _quoted_from(quote, relevant):
        return Answer(False, DECLINED, [], "model")
    if needs_check(question) and not _quote_answers(llm, question, quote):
        return Answer(False, DECLINED, [], "check")
    return Answer(True, text, cited)


CHECK_SYSTEM = (
    "You check whether a policy sentence answers a question.\n"
    "First name the action or fact the question asks about, then the action or fact the sentence states. "
    "Words with the same meaning count as the same (for example erase and remove). A different action, "
    "deadline, number or condition on the same topic is different (for example submit and close).\n"
    "Set answers to true only if both name the same thing."
)
CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "question_about": {"type": "string"},
        "sentence_about": {"type": "string"},
        "answers": {"type": "boolean"},
    },
    "required": ["question_about", "sentence_about", "answers"],
}
# Questions that ask for a value (a time, a person, an amount) are where a small model grabs a nearby rule on
# the same topic. A yes/no question is answered by any rule on the same action, which the first step already
# checks, and the second check wrongly rejected indirect answers such as "cannot approve them".
YES_NO_START = ("can ", "could ", "should ", "is ", "are ", "must ", "may ", "do ", "does ", "will ",
                "has ", "have ")


def needs_check(question: str) -> bool:
    return not question.strip().lower().startswith(YES_NO_START)


def _quote_answers(llm: OllamaClient, question: str, quote: str) -> bool:
    """A second, narrower look. Choosing the right sentence and judging whether it answers the question are
    separate steps for a small model; asked both at once it tends to accept any sentence on the topic."""
    reply = llm.chat(
        [{"role": "system", "content": CHECK_SYSTEM},
         {"role": "user", "content": f"Question: {question}\nSentence: {quote}"}],
        format=CHECK_SCHEMA, think=True,    # short input, so reasoning costs seconds, and it is the hard step
    )
    try:
        return json.loads(reply.content)["answers"] is True
    except (ValueError, KeyError, TypeError):
        return False


def _words(text: str) -> list[str]:
    return "".join(c.lower() if c.isalnum() else " " for c in text).split()


def _quoted_from(quote: str, hits: list[Hit], min_overlap: float = 0.8) -> bool:
    """True if the quote really comes from one of the sources. Small models copy imperfectly, so most of
    the quote's words appearing in one source is enough; an empty or invented quote is not."""
    words = _words(quote)
    if len(words) < 3:
        return False
    for h in hits:
        source = set(_words(h.content))
        if sum(w in source for w in words) / len(words) >= min_overlap:
            return True
    return False
