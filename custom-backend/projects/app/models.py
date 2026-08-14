"""ORM models for the projects service."""
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, String

from .db import Base


class MeetingConsent(Base):
    """One row per meeting: has this meeting's owner allowed the custom product to process
    (generate notes for / email out) that meeting's transcript. `meeting_id` is Vexa's own
    meeting identifier — the join key every downstream custom-backend service uses to check
    this before acting (see main.py's GET /consent/{id}/gate)."""

    __tablename__ = "meeting_consent"

    meeting_id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False)
    decision = Column(String, nullable=False)  # "allow" | "deny"
    decided_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
