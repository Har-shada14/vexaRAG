"""Scope resolution: does a chat question reference a specific meeting/document by date or
name? Resolves to exactly one (auto-resolved), several (ambiguous — return candidates for the
frontend to render as checkboxes), or none (global search across everything).

Deliberately NOT an LLM classification step — date/name matching against the small, already-
known candidate pool (every meeting/document actually indexed) is enough, is deterministic, and
costs no Ollama round-trip on every single chat message. Escalate only if real testing shows a
phrasing this defeats (same policy as docgen.py's intent detection)."""
import re
from datetime import date as date_cls, datetime, timedelta
from typing import Optional

from dateutil import parser as dateutil_parser

from . import vector_store

# Token-overlap threshold for name/title fuzzy matching — the fraction of a candidate's own
# distinctive tokens that must appear in the question. Tuned against real test phrasings
# ("the nightingale doc", "the meeting on July 30") rather than picked arbitrarily.
NAME_MATCH_THRESHOLD = 0.5
_STOPWORDS = {"the", "meeting", "document", "doc", "file", "about", "what", "did", "say", "was",
              "discussed", "for", "and", "with", "from"}


def _tokenize(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", s.lower()) if len(t) >= 3 and t not in _STOPWORDS}


def _name_match_score(question_tokens: set[str], name: str) -> float:
    name_tokens = _tokenize(name.rsplit(".", 1)[0])  # drop a file extension before scoring
    if not name_tokens:
        return 0.0
    return len(name_tokens & question_tokens) / len(name_tokens)


_RELATIVE_DAYS = {"today": 0, "yesterday": 1}
_DATE_TOKEN_RE = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\b"
    r"|\d{1,4}[-/]\d{1,2}(?:[-/]\d{1,4})?"
    r"|\b\d{1,2}(st|nd|rd|th)\b",
    re.IGNORECASE,
)


def _parse_date_phrase(question: str, *, now: Optional[datetime] = None) -> Optional[date_cls]:
    now = now or datetime.utcnow()
    low = question.lower()
    for kw, days_ago in _RELATIVE_DAYS.items():
        if re.search(rf"\b{kw}\b", low):
            return (now - timedelta(days=days_ago)).date()
    if not _DATE_TOKEN_RE.search(low):
        return None  # dateutil's fuzzy mode "finds" a date in almost anything — only trust it
        # when the question actually contains a recognizable date token (a month name, digits
        # separated by - or /, or an ordinal like "31st").
    try:
        return dateutil_parser.parse(question, fuzzy=True, default=now).date()
    except (ValueError, OverflowError):
        return None


def _date_matches(candidate_date: Optional[str], target: Optional[date_cls]) -> bool:
    if not target or not candidate_date:
        return False
    try:
        return candidate_date[:10] == target.isoformat()
    except (TypeError, IndexError):
        return False


def resolve_scope(question: str) -> dict:
    """{"kind": "global"} | {"kind": "resolved", meeting_ids, document_ids, meetings, documents}
    | {"kind": "ambiguous", meetings, documents} — meetings/documents are candidate dicts."""
    meetings = vector_store.known_meetings()
    documents = vector_store.known_documents()
    target_date = _parse_date_phrase(question)
    q_tokens = _tokenize(question)

    matched_meetings = [
        m for m in meetings
        if _date_matches(m.get("date"), target_date)
        or (m.get("title") and _name_match_score(q_tokens, m["title"]) >= NAME_MATCH_THRESHOLD)
    ]
    matched_documents = [
        d for d in documents
        if _date_matches(d.get("date"), target_date)
        or (d.get("filename") and _name_match_score(q_tokens, d["filename"]) >= NAME_MATCH_THRESHOLD)
    ]

    total = len(matched_meetings) + len(matched_documents)
    if total == 0:
        return {"kind": "global"}
    if total == 1:
        return {
            "kind": "resolved",
            "meeting_ids": [m["id"] for m in matched_meetings],
            "document_ids": [d["id"] for d in matched_documents],
            "meetings": matched_meetings,
            "documents": matched_documents,
        }
    return {"kind": "ambiguous", "meetings": matched_meetings, "documents": matched_documents}


def _disambiguation_score(q_tokens: set, candidate: dict, name_key: str) -> float:
    """Title/filename match OR content-snippet match — a candidate's title is often just
    "{platform} · {native_id}" with no distinguishing words at all, so free text describing WHAT
    was discussed ("the one about task codes") has nothing to match against unless the snippet
    (the summary chunk's own text) is considered too. Caught in testing: two same-day meetings
    with opaque titles were indistinguishable by title alone."""
    name_score = _name_match_score(q_tokens, candidate.get(name_key) or "")
    snippet_tokens = _tokenize(candidate.get("snippet") or "")
    snippet_score = len(snippet_tokens & q_tokens) / len(q_tokens) if q_tokens else 0.0
    return max(name_score, snippet_score)


def resolve_disambiguation(text: str, *, candidate_meetings: list[dict], candidate_documents: list[dict],
                            all_meetings: list[dict], all_documents: list[dict]) -> dict:
    """Resolves a disambiguation follow-up — a checkbox pick's positional number, free text
    describing one of the ALREADY-narrowed candidates, or (the "Other — please specify" case)
    free text naming something else entirely, matched against the full known corpus instead.
    Returns exactly one of:
      {"kind": "resolved", meeting_ids, document_ids, meetings, documents} — exactly one match
      {"kind": "ambiguous", meetings, documents} — 2+ matches (narrowed-candidate or full-corpus)
      {"kind": "none"} — nothing matched anywhere; caller must say so, never guess a scope.

    A bare number ("1", "2", ...) picks positionally from the SAME meetings-then-documents order
    the candidates were listed in (matches CandidateRow's numbering in the UI and
    rag.distinct_sources' ordering) — checked first, only against the narrowed candidates (a
    position has no meaning against the full corpus, which was never shown in that order)."""
    stripped = text.strip()
    if stripped.isdigit():
        combined = list(candidate_meetings) + list(candidate_documents)
        index = int(stripped) - 1
        if 0 <= index < len(combined):
            picked = combined[index]
            if index < len(candidate_meetings):
                return {"kind": "resolved", "meeting_ids": [picked["id"]], "document_ids": [],
                        "meetings": [picked], "documents": []}
            return {"kind": "resolved", "meeting_ids": [], "document_ids": [picked["id"]],
                    "meetings": [], "documents": [picked]}
        # Out of range — fall through to fuzzy matching below, same as free text.

    q_tokens = _tokenize(text)

    def _matches(meetings: list[dict], documents: list[dict]) -> tuple[list[dict], list[dict]]:
        m = [x for x in meetings if _disambiguation_score(q_tokens, x, "title") > 0]
        d = [x for x in documents if _disambiguation_score(q_tokens, x, "filename") > 0]
        return m, d

    matched_meetings, matched_documents = _matches(candidate_meetings, candidate_documents)
    if not matched_meetings and not matched_documents:
        # Nothing among the narrowed candidates — try the full known corpus before giving up:
        # "Other — please specify" is meant to name something not even in the original candidate
        # list, not just restate one of them in different words.
        matched_meetings, matched_documents = _matches(all_meetings, all_documents)

    total = len(matched_meetings) + len(matched_documents)
    if total == 0:
        return {"kind": "none"}
    if total == 1:
        return {
            "kind": "resolved",
            "meeting_ids": [m["id"] for m in matched_meetings],
            "document_ids": [d["id"] for d in matched_documents],
            "meetings": matched_meetings,
            "documents": matched_documents,
        }
    return {"kind": "ambiguous", "meetings": matched_meetings, "documents": matched_documents}


_GREETING_RE = re.compile(
    r"(hi|hello|hey|yo|hiya|howdy|good\s*(morning|afternoon|evening)|"
    r"thanks|thank\s*you|thx|ty|bye|goodbye|see\s*ya|ok|okay|cool|great)"
    r"[\s!.,]*",
    re.IGNORECASE,
)


def is_greeting(text: str) -> bool:
    """Plain small talk gets a normal reply, not a database lookup — a short message that is
    ENTIRELY greeting words (not a real question that happens to start with "hi")."""
    stripped = text.strip()
    if not stripped or len(stripped) > 40:
        return False
    return bool(_GREETING_RE.fullmatch(stripped))
