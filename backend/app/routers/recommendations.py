"""Recommendations API (paths as in PDF §6.2); the approval rules live in app.services.recommendations."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.auth import CurrentUser
from app.db import DbSession
from app.routers.assistant import Llm
from app.schemas.common import Page
from app.schemas.recommendations import DecisionNote, RecommendationFilters, RecommendationOut, SavingsSummary
from app.services import recommendations as service

router = APIRouter(tags=["recommendations"])


@router.post("/recommendations/{anomaly_id}/draft", response_model=RecommendationOut)
def draft_recommendation(anomaly_id: str, user: CurrentUser, db: DbSession, llm: Llm) -> RecommendationOut:
    """Run the Optimisation Agent (takes a while on a CPU); returns the open draft if there is one."""
    return service.create(db, llm, user, anomaly_id)


@router.get("/recommendations/savings", response_model=SavingsSummary)
def savings(user: CurrentUser, db: DbSession) -> SavingsSummary:
    """Savings tracked: estimated savings of executed, approved and pending recommendations (own team only
    for team leads and viewers). Monthly and one-off amounts are separate."""
    return service.savings(db, user)


@router.get("/recommendations", response_model=Page[RecommendationOut])
def list_recommendations(
    user: CurrentUser, db: DbSession, filters: Annotated[RecommendationFilters, Query()]
) -> Page[RecommendationOut]:
    return service.list_recommendations(db, user, filters)


@router.post("/recommendations/{rec_id}/approve", response_model=RecommendationOut)
def approve(rec_id: int, user: CurrentUser, db: DbSession,
            body: DecisionNote | None = None) -> RecommendationOut:
    """Only the owning team's lead (403), only while pending (409). Writes an audit_log row."""
    return service.decide(db, user, rec_id, "approved", body.note if body else None)


@router.post("/recommendations/{rec_id}/reject", response_model=RecommendationOut)
def reject(rec_id: int, user: CurrentUser, db: DbSession,
           body: DecisionNote | None = None) -> RecommendationOut:
    """Same rules as approve; the note says why. Writes an audit_log row."""
    return service.decide(db, user, rec_id, "rejected", body.note if body else None)


@router.post("/recommendations/{rec_id}/execute", response_model=RecommendationOut)
def execute(rec_id: int, user: CurrentUser, db: DbSession) -> RecommendationOut:
    """Simulated execution, only after approval (409 otherwise)."""
    return service.execute(db, user, rec_id)
