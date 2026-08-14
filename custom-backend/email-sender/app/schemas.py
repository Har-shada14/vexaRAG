"""Pydantic request/response models for email-sender."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class SendIn(BaseModel):
    platform: str
    user_id: int  # required to fetch attendees/notes on the caller's behalf


class SendLogOut(BaseModel):
    id: int
    meeting_id: str
    platform: str
    provider: str
    recipients: List[str]
    subject: str
    status: str
    error: Optional[str] = None
    sent_at: datetime


class OAuthStatusOut(BaseModel):
    gmail_configured: bool
    smtp_configured: bool  # env-var config, not OAuth — no per-user consent step for SMTP


class RetryIn(BaseModel):
    """Both optional: no body at all retries every not-yet-sent/failed recipient from the last
    attempt; `email` scopes a retry to one address (the UI's per-recipient Retry button)."""
    email: Optional[str] = None
    platform: Optional[str] = None
    user_id: Optional[int] = None


class RecipientStatusOut(BaseModel):
    email: str
    status: str  # "sent" | "failed_bad_recipient" | "failed_transient" | "failed_auth"
    error: Optional[str] = None
    attempts: int
    updated_at: datetime


class MeetingEmailStatusOut(BaseModel):
    """GET /status/{meeting_id} — everything the meeting page's status widget needs in one call:
    overall state, per-recipient breakdown (so a failed recipient can be retried individually),
    and whether a retry is even possible (a manual retry needs platform/user_id, which are only
    known once at least one /send attempt has been logged for this meeting)."""
    meeting_id: str
    overall_status: str  # "not_sent" | "sent" | "partially_sent" | "failed" | "skipped_consent_denied"
    total_recipients: int
    sent_count: int
    subject: Optional[str] = None
    last_attempt_at: Optional[datetime] = None
    recipients: List[RecipientStatusOut] = []
    can_retry: bool = False
