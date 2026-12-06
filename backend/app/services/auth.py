"""Login check and the user profile (decisions.md D-037). Token creation lives in app.auth."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Team, User
from app.schemas.auth import UserOut
from app.security import hash_password, verify_password
from app.services.errors import AuthenticationError

# Checked when the email is unknown, so a wrong email takes as long as a wrong password
# (otherwise response times would reveal which emails exist).
_DUMMY_HASH = hash_password("not-a-real-password")


def authenticate(db: Session, email: str, password: str) -> User:
    """The active user with this email + password, else AuthenticationError (one message for every
    failure, so the API doesn't reveal whether the email exists)."""
    user = db.scalars(select(User).where(User.email == email.strip().lower())).one_or_none()
    password_ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        raise AuthenticationError("Invalid email or password")
    return user


def user_out(db: Session, user: User) -> UserOut:
    team = db.get(Team, user.team_id) if user.team_id else None
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=user.role,
                   team_id=user.team_id, team_name=team.name if team else None)
