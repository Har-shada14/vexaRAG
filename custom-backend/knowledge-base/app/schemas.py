"""Pydantic request/response models for knowledge-base."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: str
    filename: str
    file_type: str
    status: str
    error_message: Optional[str] = None
    chunk_count: Optional[int] = None
    upload_date: datetime
    meeting_id: Optional[str] = None
    project_id: Optional[str] = None
    source: str = "uploaded"  # "uploaded" | "generated_chat" — drives the Sources list badge

    model_config = {"from_attributes": True}


class Citation(BaseModel):
    source_type: str  # "document" | "meeting"
    id: str
    name: str  # filename (document) or title (meeting)
    location: Optional[str] = None  # e.g. "page 3", "slide 2", "summary", "action items"


class MeetingCandidate(BaseModel):
    id: str
    title: str
    date: Optional[str] = None


class DocumentCandidate(BaseModel):
    id: str
    filename: str
    date: Optional[str] = None


class Candidates(BaseModel):
    meetings: List[MeetingCandidate] = []
    documents: List[DocumentCandidate] = []


class ChatIn(BaseModel):
    question: str
    # Which thread this belongs to. Omitted (None) → /chat mints a NEW conversation_id (the
    # "+ New Chat" case); given → the message continues that existing thread. The client is the
    # one deciding this (its own in-memory "active conversation" state) — the server has no
    # session concept, it just does what it's told.
    conversation_id: Optional[str] = None
    # Explicit scope — set once the caller (a prior checkbox selection) already knows exactly
    # which meeting(s)/document(s) to search. Skips resolution entirely.
    meeting_ids: Optional[List[str]] = None
    document_ids: Optional[List[str]] = None
    # A prior /chat call returned `candidates` (ambiguous); the caller re-sends the SAME
    # candidate id lists plus free text instead of a checkbox pick, and resolution fuzzy-matches
    # `disambiguation_text` against ONLY those candidates — never the whole universe again.
    candidate_meeting_ids: Optional[List[str]] = None
    candidate_document_ids: Optional[List[str]] = None
    disambiguation_text: Optional[str] = None


class GeneratedDocumentOut(BaseModel):
    filename: str
    download_url: str
    format: str


class ChatOut(BaseModel):
    status: str  # "answered" | "ambiguous" | "not_found"
    # "not_found" is returned only for a disambiguation_text ("Other — please specify") follow-up
    # that matched nothing at all — neither the narrowed candidates nor the full known corpus.
    # No answer/candidates are set; the caller must tell the user plainly and let them retry or
    # use the checkboxes, never silently fall back to an unscoped or invented answer.
    #
    # Always present, even for "ambiguous"/"not_found" — the caller must echo this BACK on the
    # disambiguation follow-up (candidate_meeting_ids/disambiguation_text call) so the eventual
    # resolved answer lands in the SAME thread as the question that triggered the ambiguity,
    # not a new one.
    conversation_id: str
    answer: Optional[str] = None
    citations: List[Citation] = []
    resolved: Optional[Candidates] = None  # which meeting(s)/document(s) the answer actually used (None = global search)
    candidates: Optional[Candidates] = None  # present only when status == "ambiguous"
    generated_document: Optional[GeneratedDocumentOut] = None
    # The persisted chat_history row's id (None for "ambiguous" — nothing is persisted for an
    # intermediate disambiguation step). Lets the UI offer a delete action on a message from the
    # CURRENT session immediately, not only after a reload surfaces it via GET /chat/history.
    history_id: Optional[str] = None


class ChatHistoryEntry(BaseModel):
    id: str
    question: str
    answer: Optional[str] = None
    citations: List[Citation] = []
    resolved_scope: Optional[Candidates] = None
    status: str  # "answered" | "refused"
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatHistoryPage(BaseModel):
    entries: List[ChatHistoryEntry]
    has_more: bool


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str  # derived from the thread's first question
    last_updated: datetime


class ConversationList(BaseModel):
    conversations: List[ConversationSummary]
