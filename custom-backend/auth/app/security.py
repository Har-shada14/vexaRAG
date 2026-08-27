"""Password hashing + policy, and JWT issuance/verification. No prior art to match anywhere else
in custom-backend (checked — nothing else in the repo hashes a password or issues a JWT), so the
choices here are fresh: passlib[bcrypt] for hashing (the library already pre-selected in this
service's own requirements.txt), python-jose for JWT (same).

AUTH_JWT_SECRET has NO insecure default and is required at import time — unlike a webhook secret
that can reasonably default to "unverified, dev only," a secret that lets anyone forge a session
token for any user should never ship with a predictable fallback baked into the repo.
"""
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

JWT_SECRET = os.environ["AUTH_JWT_SECRET"]
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TTL = timedelta(hours=24)
REFRESH_TOKEN_TTL = timedelta(days=30)
RESET_TOKEN_TTL = timedelta(minutes=30)

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Password policy: minimum length 10 (the 8-char floor common a decade ago is now widely
# considered too short — see NIST SP 800-63B's push toward length over complexity, though the
# requester's own proposed digit+symbol rule is kept too since it's simple and adds real
# resistance to trivial/dictionary passwords at negligible user cost) + at least one digit + at
# least one symbol. Case-mixing is deliberately NOT required — it adds friction without much
# real resistance once length + digit + symbol are already required, and modern guidance
# increasingly drops mandatory case-mixing.
PASSWORD_MIN_LENGTH = 10
_DIGIT_RE = re.compile(r"\d")
_SYMBOL_RE = re.compile(r"[^\w\s]")


def password_policy_errors(password: str) -> list[str]:
    """Returns a list of human-readable violations (empty = policy satisfied) — plural so
    /register can report every problem at once instead of making the user retry one at a time."""
    errors = []
    if len(password) < PASSWORD_MIN_LENGTH:
        errors.append(f"must be at least {PASSWORD_MIN_LENGTH} characters")
    if not _DIGIT_RE.search(password):
        errors.append("must contain at least one number")
    if not _SYMBOL_RE.search(password):
        errors.append("must contain at least one symbol")
    return errors


def hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _pwd_context.verify(password, password_hash)


# A fixed, precomputed hash to verify a dummy password against when the looked-up user doesn't
# exist — keeps /login's response latency roughly constant whether or not the email is real, so
# a timing side-channel can't be used to enumerate accounts even though the error message itself
# is already identical either way.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def verify_password_constant_time_if_missing() -> None:
    """Call this on the "user not found" branch of /login — burns the same bcrypt-verify cost a
    real lookup would have paid, without leaking whether it actually matched anything."""
    _pwd_context.verify(secrets.token_urlsafe(16), _DUMMY_HASH)


def create_access_token(*, user_id: str, email: str, department_id: Optional[str] = None, role: Optional[str] = None) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires_at = now + ACCESS_TOKEN_TTL
    payload = {"sub": user_id, "email": email, "type": "access", "iat": now, "exp": expires_at}
    if department_id:
        payload["department_id"] = department_id
    if role:
        payload["role"] = role
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM), expires_at


def decode_access_token(token: str) -> Optional[dict]:
    """None on any decode/verification failure (expired, wrong signature, wrong type) — callers
    turn that into a 401, never a 500; a malformed/expired token is an expected client error."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError:
        return None
    if payload.get("type") != "access":
        return None
    return payload


def as_aware_utc(dt: datetime) -> datetime:
    """SQLite (tests only — see db.py) round-trips a `DateTime(timezone=True)` column as a NAIVE
    datetime even though it was written tz-aware; real Postgres preserves the tzinfo correctly.
    Every value this service persists is already UTC, so a naive value read back just needs UTC
    reattached before comparing it against a fresh `datetime.now(timezone.utc)` — without this,
    that comparison raises TypeError under sqlite but works fine under Postgres, which would make
    the bug invisible until it hit a real deployment."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def new_opaque_token() -> str:
    """A high-entropy random token for refresh/reset tokens — NOT a JWT. Deliberately opaque so
    the only way to use it is the round-trip through this service's own DB-backed lookup (see
    RefreshToken/PasswordResetToken), which is what makes revocation/single-use possible; a
    self-contained JWT refresh token would be valid until its own expiry no matter what the
    server-side row said."""
    return secrets.token_urlsafe(32)


def hash_opaque_token(token: str) -> str:
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()
