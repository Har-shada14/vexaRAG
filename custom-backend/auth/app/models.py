"""ORM models for auth's own user/session/reset-token store — deliberately separate from Vexa's
own admin-api `users` table (see README): this product's own end-users and Vexa's self-host
OAuth users are different concerns, so they get their own identity store rather than reusing
admin-api's bearer-token model (which has no password at all)."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String

from .db import Base


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """One row per registered account. `password_hash` is a bcrypt hash (via passlib) — the
    plaintext password is never stored or logged anywhere. `email` is the natural login
    identifier, so it's unique + indexed; comparisons are done against the lowercased form
    (normalized at the request boundary in main.py, not here) so two accounts can't differ only
    by case."""

    __tablename__ = "users"

    id = Column(String, primary_key=True, default=_new_id)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RefreshToken(Base):
    """One row per issued refresh token, so a token can actually be revoked/rotated — a bare
    stateless JWT refresh token can't be invalidated before its own expiry, which is the standard
    weakness this table exists to close. Only `token_hash` (sha256 of the raw token) is stored,
    never the raw token itself — same reasoning as password_hash, even though this value is
    high-entropy random rather than a user-chosen secret. `revoked_at` is set both on explicit
    logout and on rotation (POST /refresh always issues a new refresh token and revokes the one
    it was given, so a stolen-and-reused old token is detectable/blocked)."""

    __tablename__ = "refresh_tokens"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    token_hash = Column(String, nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_refresh_tokens_user_id", "user_id"),
    )


class PasswordResetToken(Base):
    """One row per requested password reset — single-use (`used_at`) and time-limited
    (`expires_at`, 30 minutes from issuance per main.py). Only `token_hash` is stored; the raw
    token is logged once at request time (email-sender isn't wired up for this yet — see
    main.py's `_log_reset_link`) and never persisted or recoverable from the DB afterward, same
    reasoning as RefreshToken.token_hash."""

    __tablename__ = "password_reset_tokens"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    token_hash = Column(String, nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_password_reset_tokens_user_id", "user_id"),
    )
