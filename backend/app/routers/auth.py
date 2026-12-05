from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser, create_access_token
from app.core.config import get_settings
from app.db import DbSession
from app.models import Team, User
from app.security import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

# Checked when the email is unknown, so a wrong email takes as long as a wrong password
# (otherwise response times would reveal which emails exist).
_DUMMY_HASH = hash_password("not-a-real-password")


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: Literal["admin", "finops", "team_lead", "viewer"]
    team_id: str | None
    team_name: str | None


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int          # seconds
    user: UserOut


def _user_out(user: User, db: Session) -> UserOut:
    team = db.get(Team, user.team_id) if user.team_id else None
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=user.role,
                   team_id=user.team_id, team_name=team.name if team else None)


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: DbSession) -> LoginResponse:
    """Exchange email + password for a bearer token."""
    user = db.scalars(select(User).where(User.email == body.email.strip().lower())).one_or_none()
    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        # One message for every failure: don't reveal whether the email exists.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return LoginResponse(
        access_token=create_access_token(user),
        expires_in=get_settings().jwt_expire_minutes * 60,
        user=_user_out(user, db),
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser, db: DbSession) -> UserOut:
    """The logged-in user (used by the frontend to restore a session after a page refresh)."""
    return _user_out(user, db)
