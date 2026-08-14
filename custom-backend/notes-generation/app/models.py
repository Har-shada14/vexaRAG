"""ORM models for notes-generation."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, String, Text

from .db import Base


class MeetingNote(Base):
    """One row per meeting: the generated notes, linked by Vexa's native meeting id (the same
    key the consent gate and the terminal's ConsentChip use — projects.meeting_consent.meeting_id)."""

    __tablename__ = "meeting_notes"

    meeting_id = Column(String, primary_key=True)  # native_meeting_id
    platform = Column(String, nullable=False)
    summary = Column(Text, nullable=False)
    decisions = Column(JSON, nullable=False, default=list)          # list[str]
    action_items = Column(JSON, nullable=False, default=list)       # list[{"item": str, "owner": str|None}]
    raw_response = Column(Text, nullable=True)  # the model's raw output, kept for debugging bad parses
    model_used = Column(String, nullable=False)
    generated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
