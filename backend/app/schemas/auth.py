from typing import Literal

from pydantic import BaseModel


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


class TokenResponse(BaseModel):
    """The OAuth2 token response (RFC 6749 §5.1): what POST /auth/token returns."""
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int          # seconds


class LoginResponse(TokenResponse):
    """POST /auth/login also returns the user, so the frontend needs no second call."""
    user: UserOut
