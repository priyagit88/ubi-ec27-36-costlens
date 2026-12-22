import pytest

from app.routers import auth as auth_router


@pytest.fixture(autouse=True)
def fresh_login_throttle():
    """Wrong-password tests must not lock each other out: every test starts with an empty throttle."""
    auth_router.throttle.reset()
