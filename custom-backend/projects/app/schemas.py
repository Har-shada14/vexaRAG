"""Pydantic request/response models for consent endpoints."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class ConsentDecisionIn(BaseModel):
    user_id: str
    decision: Literal["allow", "deny"]


class ConsentStatusOut(BaseModel):
    meeting_id: str
    status: Literal["needed", "granted", "denied"]
    user_id: Optional[str] = None
    decided_at: Optional[datetime] = None
