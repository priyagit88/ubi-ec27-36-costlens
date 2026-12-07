from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import db
from app.core.llm import get_llm

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    database: Literal["up", "down"]
    ai: Literal["up", "no_model", "down"] = Field(
        description="Local language models (Ollama): up = ready; no_model = Ollama runs but a model is "
                    "still downloading or missing; down = Ollama not reachable.")


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness check. Always 200 while the API process runs; the database and AI status are reported
    separately, so the app keeps working (without AI features) while the models download."""
    database = "up" if db.database_is_up() else "down"
    return HealthResponse(status="ok", database=database, ai=get_llm().status())
