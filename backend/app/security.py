"""Password hashing with Argon2 via pwdlib (decisions.md D-036). Login (B.5) uses verify_password."""

from pwdlib import PasswordHash

# recommended() = Argon2 with sensible default cost settings.
_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _hasher.verify(password, password_hash)
