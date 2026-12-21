"""Policy search and question answering: the database side of ai/policy.py and ai/rag.py."""

from sqlalchemy import Float, delete, func, select
from sqlalchemy.orm import Session

from ai.llm import LLMError, OllamaClient
from ai.policy import corpus_hash, load_chunks, topics
from ai.rag import TOP_K, Answer, Hit, answer_question, query_text
from app.models import PolicyChunk
from app.schemas.assistant import AssistantAnswer, Citation, Topic
from app.services.errors import AIUnavailableError, InvalidRequestError

_INDEX_LOCK = 720_052       # any fixed number: two requests must not rebuild the index at once


def ensure_index(db: Session, llm: OllamaClient) -> None:
    """Embed the policy sections if the table is empty or the documents (or embedding model) changed.
    Done on first use, not at startup, because the models may still be downloading then."""
    chunks = load_chunks()
    wanted = corpus_hash(chunks, llm.embed_model)

    def current() -> bool:
        rows = db.execute(select(PolicyChunk.corpus_hash, func.count()).group_by(PolicyChunk.corpus_hash))
        return [tuple(r) for r in rows] == [(wanted, len(chunks))]

    if current():
        return
    db.execute(select(func.pg_advisory_xact_lock(_INDEX_LOCK)))
    if not current():
        vectors = llm.embed([c.embed_text for c in chunks])
        db.execute(delete(PolicyChunk))
        db.add_all(PolicyChunk(doc_id=c.doc_id, doc_title=c.doc_title, section=c.section, content=c.content,
                               corpus_hash=wanted, embedding=v)
                   for c, v in zip(chunks, vectors, strict=True))
    db.commit()


def list_topics() -> list[Topic]:
    return [Topic(id=doc_id, title=title) for doc_id, title in topics(load_chunks()).items()]


def search(db: Session, llm: OllamaClient, question: str, limit: int = TOP_K,
           only: list[str] | None = None) -> list[Hit]:
    """The sections closest in meaning to the question (pgvector cosine distance).
    `only`: metadata filter, a list of policy documents (doc_id) to search in; None searches all."""
    ensure_index(db, llm)
    vector = llm.embed([query_text(question)])[0]
    distance = PolicyChunk.embedding.op("<=>", return_type=Float)(vector).label("distance")
    query = select(PolicyChunk, distance)
    if only:
        query = query.where(PolicyChunk.doc_id.in_(only))
    rows = db.execute(query.order_by(distance, PolicyChunk.id).limit(limit))
    return [Hit(c.doc_id, c.doc_title, c.section, c.content, 1 - float(d)) for c, d in rows]


def answer(db: Session, llm: OllamaClient, question: str, topic: str | None = None) -> Answer:
    return answer_question(llm, question, search(db, llm, question, only=[topic] if topic else None))


def ask(db: Session, llm: OllamaClient, question: str, topic: str | None = None) -> AssistantAnswer:
    if topic and topic not in topics(load_chunks()):
        raise InvalidRequestError(f"Unknown policy topic '{topic}'")
    try:
        result = answer(db, llm, question, topic)
    except LLMError as exc:
        raise AIUnavailableError("The AI model is unavailable, please try again shortly") from exc
    return AssistantAnswer(
        answered=result.answered, answer=result.answer,
        citations=[Citation(doc_id=h.doc_id, title=h.doc_title, section=h.section, text=h.content)
                   for h in result.citations],
    )
