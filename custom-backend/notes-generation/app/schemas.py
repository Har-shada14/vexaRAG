"""Pydantic request/response models for notes-generation."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class ActionItem(BaseModel):
    item: str
    owner: Optional[str] = None  # the responsible person, when identifiable from the transcript


class GenerateIn(BaseModel):
    platform: str
    # Required to call meeting-api's GET /transcripts/{platform}/{native} (x-user-id header) —
    # notes-generation has no independent identity of its own to resolve this from.
    user_id: int


class NotesOut(BaseModel):
    meeting_id: str
    platform: str
    summary: str
    decisions: List[str]
    action_items: List[ActionItem]
    model_used: str
    generated_at: datetime
