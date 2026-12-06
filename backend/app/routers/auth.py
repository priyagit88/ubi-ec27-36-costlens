"""Login API (decisions.md D-037); the password check is in app.services.auth, tokens in app.auth."""

from fastapi import APIRouter

from app.auth import CurrentUser, create_access_token
from app.core.config import get_settings
from app.db import DbSession
from app.schemas.auth import LoginRequest, LoginResponse, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: DbSession) -> LoginResponse:
    """Exchange email + password for a bearer token."""
    user = auth_service.authenticate(db, body.email, body.password)
    return LoginResponse(
        access_token=create_access_token(user),
        expires_in=get_settings().jwt_expire_minutes * 60,
        user=auth_service.user_out(db, user),
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser, db: DbSession) -> UserOut:
    """The logged-in user (used by the frontend to restore a session after a page refresh)."""
    return auth_service.user_out(db, user)
