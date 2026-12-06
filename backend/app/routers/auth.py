"""Login API (decisions.md D-037, D-045); the password check is in app.services.auth, tokens in app.auth.

Two ways in, one password check:
- POST /auth/login  JSON {email, password}; returns the token + the user (used by the frontend).
- POST /auth/token  the standard OAuth2 password form (username = email); returns only the token.
                    Used by the Authorize button in /docs and by any OAuth2 client.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.auth import CurrentUser, create_access_token
from app.core.config import get_settings
from app.db import DbSession
from app.schemas.auth import LoginRequest, LoginResponse, TokenResponse, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _expires_in() -> int:
    return get_settings().jwt_expire_minutes * 60


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: DbSession) -> LoginResponse:
    """Exchange email + password (JSON) for a bearer token and the user's profile."""
    user = auth_service.authenticate(db, body.email, body.password)
    return LoginResponse(access_token=create_access_token(user), expires_in=_expires_in(),
                         user=auth_service.user_out(db, user))


@router.post("/token", response_model=TokenResponse)
def token(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession) -> TokenResponse:
    """OAuth2 password flow: form fields `username` (your email) and `password`. Scopes are not used."""
    user = auth_service.authenticate(db, form.username, form.password)
    return TokenResponse(access_token=create_access_token(user), expires_in=_expires_in())


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser, db: DbSession) -> UserOut:
    """The logged-in user (used by the frontend to restore a session after a page refresh)."""
    return auth_service.user_out(db, user)
