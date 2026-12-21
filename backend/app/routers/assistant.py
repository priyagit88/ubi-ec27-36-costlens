"""Policy assistant (chat) API: a question in, a cited answer (or a refusal) out. Paths as in PDF §6.2."""

from typing import Annotated

from fastapi import APIRouter, Depends

from ai.llm import OllamaClient
from app.auth import CurrentUser
from app.core.llm import get_llm
from app.db import DbSession
from app.schemas.assistant import AssistantAnswer, Question, Topic
from app.services import policy

router = APIRouter(prefix="/chat", tags=["chat"])

Llm = Annotated[OllamaClient, Depends(get_llm)]


@router.get("/topics", response_model=list[Topic])
def topics(_: CurrentUser) -> list[Topic]:
    """The policy documents a question can be limited to (the `topic` of POST /chat)."""
    return policy.list_topics()


@router.post("", response_model=AssistantAnswer)
def ask(body: Question, _: CurrentUser, db: DbSession, llm: Llm) -> AssistantAnswer:
    """Answers only from the policy documents, with the sections used. `topic` limits the search to one
    document (422 if unknown). 503 while the model is unavailable."""
    return policy.ask(db, llm, body.question, body.topic)
