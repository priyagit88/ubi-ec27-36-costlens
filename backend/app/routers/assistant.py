"""Policy assistant API: a question in, a cited answer (or a refusal) out."""

from typing import Annotated

from fastapi import APIRouter, Depends

from ai.llm import OllamaClient
from app.auth import CurrentUser
from app.core.llm import get_llm
from app.db import DbSession
from app.schemas.assistant import AssistantAnswer, Question
from app.services import policy

router = APIRouter(prefix="/assistant", tags=["assistant"])

Llm = Annotated[OllamaClient, Depends(get_llm)]


@router.post("/ask", response_model=AssistantAnswer)
def ask(body: Question, _: CurrentUser, db: DbSession, llm: Llm) -> AssistantAnswer:
    """Answers only from the policy documents, with the sections used. 503 while the model is unavailable."""
    return policy.ask(db, llm, body.question)
