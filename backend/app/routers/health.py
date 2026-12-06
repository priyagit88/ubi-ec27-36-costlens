from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app import db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    database: Literal["up", "down"]


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness check. Always 200 while the API process runs; DB status is reported separately."""
    return HealthResponse(status="ok", database="up" if db.database_is_up() else "down")
