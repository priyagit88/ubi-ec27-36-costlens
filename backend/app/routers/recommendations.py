"""Recommendations API; the approval rules live in app.services.recommendations."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.auth import CurrentUser
from app.db import DbSession
from app.routers.assistant import Llm
from app.schemas.common import Page
from app.schemas.recommendations import Decision, RecommendationFilters, RecommendationOut
from app.services import recommendations as service

router = APIRouter(tags=["recommendations"])


@router.post("/anomalies/{anomaly_id}/recommendation", response_model=RecommendationOut)
def draft_recommendation(anomaly_id: str, user: CurrentUser, db: DbSession, llm: Llm) -> RecommendationOut:
    """Run the Optimisation Agent (takes a while on a CPU); returns the open draft if there is one."""
    return service.create(db, llm, user, anomaly_id)


@router.get("/recommendations", response_model=Page[RecommendationOut])
def list_recommendations(
    user: CurrentUser, db: DbSession, filters: Annotated[RecommendationFilters, Query()]
) -> Page[RecommendationOut]:
    return service.list_recommendations(db, user, filters)


@router.post("/recommendations/{rec_id}/decision", response_model=RecommendationOut)
def decide(rec_id: int, body: Decision, user: CurrentUser, db: DbSession) -> RecommendationOut:
    """Approve or reject: only the owning team's lead (403), only while pending (409)."""
    return service.decide(db, user, rec_id, body)


@router.post("/recommendations/{rec_id}/execute", response_model=RecommendationOut)
def execute(rec_id: int, user: CurrentUser, db: DbSession) -> RecommendationOut:
    """Simulated execution, only after approval (409 otherwise)."""
    return service.execute(db, user, rec_id)
