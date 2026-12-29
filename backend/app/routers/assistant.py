"""Policy assistant (chat) API: a question in, a cited answer (or a refusal) out. Paths as in PDF §6.2."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from ai.llm import OllamaClient
from app.auth import CurrentUser
from app.core.llm import get_llm
from app.db import DbSession
from app.schemas.assistant import AssistantAnswer, Question, Topic
from app.services import policy

router = APIRouter(prefix="/chat", tags=["chat"])

Llm = Annotated[OllamaClient, Depends(get_llm)]

CLIENT_CLOSED_REQUEST = 499     # usual code for "the caller gave up"; only our log sees it


@router.get("/topics", response_model=list[Topic])
def topics(_: CurrentUser) -> list[Topic]:
    """The policy documents a question can be limited to (the `topic` of POST /chat)."""
    return policy.list_topics()


@router.post("", response_model=AssistantAnswer)
async def ask(body: Question, request: Request, _: CurrentUser, db: DbSession, llm: Llm) -> AssistantAnswer:
    """Answers only from the policy documents, with the sections used. `topic` limits the search to one
    document (422 if unknown). 503 while the model is unavailable. If the caller closes the request (Stop
    button, page refresh), the model is stopped too, so the next question doesn't wait behind it."""
    llm = llm.for_one_request()
    work = asyncio.create_task(run_in_threadpool(policy.ask, db, llm, body.question, body.topic))
    # The question is already read, so the only message left to receive is "the caller has gone".
    # (request.is_disconnected() never sees it here: our logging middleware is in between.)
    gone = asyncio.create_task(request.receive())
    await asyncio.wait({work, gone}, return_when=asyncio.FIRST_COMPLETED)
    if work.done():
        gone.cancel()
        return work.result()
    llm.stop()
    await asyncio.wait({work})          # the thread still uses the database session: let it end first
    work.exception()                    # expected ("Stopped by the user"), so it isn't reported
    raise HTTPException(CLIENT_CLOSED_REQUEST, detail="Stopped by the user")
