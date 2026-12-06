"""Audit trail API (decisions.md D-046): read-only; there is deliberately no way to edit or delete entries."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.auth import ALL_TEAMS_ROLES, require_roles
from app.db import DbSession
from app.models import User
from app.schemas.audit import AuditEntry, AuditFilters
from app.schemas.common import Page
from app.services import audit as audit_service

router = APIRouter(prefix="/audit", tags=["audit"])

AllTeamsUser = Annotated[User, Depends(require_roles(*ALL_TEAMS_ROLES))]


@router.get("", response_model=Page[AuditEntry])
def list_audit(_: AllTeamsUser, db: DbSession, filters: Annotated[AuditFilters, Query()]) -> Page[AuditEntry]:
    """Who changed what and when, newest first, paged with `limit`/`offset`. Admin and finops only."""
    return audit_service.list_entries(db, filters)
