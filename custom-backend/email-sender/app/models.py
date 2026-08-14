"""ORM models for email-sender."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Integer, String, Text

from .db import Base


class SendLog(Base):
    """One row per /send (or /send/.../retry) call — the batch-level outcome. `status` is a
    rollup over that call's RecipientOutcome rows: "sent" (all succeeded), "partially_sent" (some
    failed), "failed" (none succeeded), or one of the gate-level "skipped_*" statuses when the
    attempt never reached per-recipient sending at all. Never stores the notes body itself (that's
    notes-generation's job); this is the audit trail. `user_id` is kept so a later manual retry
    (POST /send/{id}/retry) can re-fetch attendees/notes without the caller having to resupply it."""

    __tablename__ = "send_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(String, nullable=False)  # native_meeting_id
    platform = Column(String, nullable=False)
    user_id = Column(Integer, nullable=True)
    provider = Column(String, nullable=False)  # "gmail" | "smtp"
    recipients = Column(JSON, nullable=False, default=list)  # list[str] (email addresses attempted)
    subject = Column(String, nullable=False)
    status = Column(String, nullable=False)
    # "sent" | "partially_sent" | "failed" | "skipped_not_configured" | "skipped_no_attendees"
    # | "skipped_consent_denied"
    error = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class RecipientOutcome(Base):
    """One row per recipient per send attempt — the granularity the UI's per-meeting status and
    the "Retry" button need (retrying one bad address must not re-send to everyone who already
    got it). `attempts` counts transient-retry attempts actually made for this row."""

    __tablename__ = "recipient_outcome"

    id = Column(Integer, primary_key=True, autoincrement=True)
    send_log_id = Column(Integer, nullable=False)
    meeting_id = Column(String, nullable=False)  # denormalized — GET /status/{meeting_id} reads by this alone
    email = Column(String, nullable=False)
    status = Column(String, nullable=False)
    # "sent" | "failed_bad_recipient" | "failed_transient" | "failed_auth"
    error = Column(Text, nullable=True)
    attempts = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class OAuthCredential(Base):
    """One row per provider — the refresh token that survives across access-token expiry.
    NEVER returned in any API response body; only presence/absence is ever reported."""

    __tablename__ = "oauth_credentials"

    provider = Column(String, primary_key=True)  # "gmail" — the only provider with per-user OAuth now (smtp is env-var config, no DB row)
    refresh_token = Column(Text, nullable=False)
    account_label = Column(String, nullable=True)  # e.g. the email address it was granted for
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
