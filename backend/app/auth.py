"""Login tokens (JWT) and role checks (decisions.md D-037).

Flow: POST /auth/login (JSON, used by the frontend) or POST /auth/token (the standard OAuth2 password form,
used by the Authorize button in /docs, decisions.md D-045) checks email + password and returns a signed JWT.
The client sends it back on every request as `Authorization: Bearer <token>`. `get_current_user` verifies
the signature and expiry, then loads the user; `require_roles(...)` additionally limits an endpoint to
some roles.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import get_settings
from app.db import DbSession
from app.models import User
from app.services.errors import PermissionDeniedError

ALGORITHM = "HS256"

# OAuth2 password flow: reads `Authorization: Bearer <token>`; tokenUrl tells /docs where to log in.
# auto_error=False: we raise our own 401 with a clear message instead of FastAPI's default one.
_oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def create_access_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),          # who the token belongs to
        "role": user.role,            # for the frontend; the backend always re-reads the role from the DB
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Return the token's claims, or raise 401 if it is expired, tampered with or malformed."""
    try:
        return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Session expired, please log in again") from exc
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("Invalid token") from exc


def get_current_user(
    request: Request,
    token: Annotated[str | None, Depends(_oauth2)],
    db: DbSession,
) -> User:
    if not token:
        raise _unauthorized("Not logged in")
    claims = decode_access_token(token)
    # Load the user fresh: a deactivated user or a changed role takes effect immediately.
    user = db.get(User, int(claims["sub"]))
    if user is None or not user.is_active:
        raise _unauthorized("User not found or inactive")
    request.state.user_id = user.id  # for the request log line (app/core/observability.py)
    return user


# Use as a parameter type in endpoints: `def endpoint(user: CurrentUser)`.
CurrentUser = Annotated[User, Depends(get_current_user)]


ALL_TEAMS_ROLES = ("admin", "finops")


def visible_team(user: User, requested: str | None) -> str | None:
    """Team filter to apply for this user; None means "all teams". admin and finops see every team
    (incl. "untagged"); team_lead and viewer only their own team, asking for another one -> 403."""
    if user.role in ALL_TEAMS_ROLES:
        return requested
    if requested and requested != user.team_id:
        # A service error (not HTTPException), because services call this too (decisions.md D-044).
        raise PermissionDeniedError("You can only see your own team's data")
    return user.team_id


def require_roles(*roles: str) -> Callable[..., User]:
    """Dependency factory, e.g. `Annotated[User, Depends(require_roles("admin", "finops"))]`.
    Wrong role -> 403."""

    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Requires role: {', '.join(roles)}")
        return user

    return checker
