"""Shared retrieval-augmented generation: retrieve chunks, build a grounded prompt, call
Ollama. Used by both /chat's plain Q&A path and docgen.py's drafting path (higher top_k).

Database-only guardrail: if nothing relevant survives retrieval for the resolved scope, this
NEVER calls Ollama — it returns the fixed refusal directly. Relying on the prompt alone to make
the model refuse is not a guarantee; a hard check on retrieved-chunk count is."""
import os
from typing import List, Optional

from . import ollama_client
from .schemas import Citation
from .vector_store import retrieve

NOTHING_FOUND = "I couldn't find anything about that in your meetings or documents."

ANSWER_PROMPT = """The context below has ALREADY been correctly identified as what the user is \
asking about — do not second-guess or comment on whether it's the right meeting/document, and \
ignore any date or meeting/document description in the question itself once you're past \
understanding what's being asked; it was only there to help find this context, not something \
to verify against the text. Just answer the substantive part of the question using ONLY the \
context below — it is the ONLY knowledge you have access to for this; do not use anything you \
already know about the topic from your own training. If the context does not contain the \
answer to the substantive question, say so plainly — do not guess or fill in from general \
knowledge.

Write a genuine answer in your own words, specifically addressed to the question above — e.g. \
an "explain"/"what is this about" question wants a framed explanation, a "summarize" question \
wants a condensed overview, not the same response shape for both. NEVER reply by pasting, or \
lightly rewording, a sentence from the context verbatim as if that alone were the answer — this \
applies even when the context is very short and there is little to add: a short context still \
gets a real, if brief, answer in your own words (e.g. "This is a short test recording whose only \
content is X" reframes it; repeating "X" alone does not).

CONTEXT:
{context}

QUESTION:
{question}

ANSWER:
"""

# Applied ONLY for cross-source search (no explicit meeting/document scope) — with an explicit
# scope the caller deliberately asked about that meeting/document, so a weak-similarity chunk is
# still the right (if imperfect) answer, not noise to drop. Without a scope, an unrelated
# meeting/document can otherwise ride along as a false citation just because top_k wasn't full
# (#kb-1: a 2-chunk store returned an unrelated policy doc as a "source" for a budget question,
# scoring 0.48 against the real answer's 0.76).
#
# Two-part filter, both caught empirically, not guessed at:
# - MIN_RELEVANCE_SCORE is a FLOOR on the TOP score only. If even the best match is this weak,
#   NOTHING is relevant — return zero chunks so answer_question's guardrail refuses outright,
#   rather than handing Ollama a weak chunk and hoping it declines to use it (#kb-3: it usually
#   does decline, but "usually" is not a guarantee — a real gap this dataset exposed, since the
#   fallback used to keep the single best match even below the floor).
# - RELEVANCE_MARGIN then keeps only chunks close to that top score. An absolute floor alone
#   doesn't generalize across embedding score distributions: this dataset's genuinely irrelevant
#   chunks cluster at 0.62-0.66 — comfortably above a 0.55 floor tuned on an earlier, different
#   dataset (where the real gap was 0.76 vs 0.48) — so a relative margin from whatever the top
#   score actually is, is the part doing the real work.
MIN_RELEVANCE_SCORE = float(os.environ.get("KB_MIN_RELEVANCE_SCORE", "0.55"))
RELEVANCE_MARGIN = float(os.environ.get("KB_RELEVANCE_MARGIN", "0.03"))


def filter_relevant(nodes, *, scoped: bool):
    if scoped or not nodes:
        return nodes
    top_score = max((n.score or 0) for n in nodes)
    if top_score < MIN_RELEVANCE_SCORE:
        return []
    return [n for n in nodes if (n.score or 0) >= top_score - RELEVANCE_MARGIN]


def distinct_sources(nodes) -> dict:
    """{"meetings": [...], "documents": [...]} — one entry per DISTINCT source among `nodes`,
    first-seen order, carrying only id/title-or-filename/date (title/date, never chunk content —
    this is also what gets shown to the user before they've picked one, so it must never leak a
    summary). This same ordering is what a "1"/"2"/... free-text pick counts against in
    scope.resolve_disambiguation — meetings first, then documents, matching how this function
    lists them."""
    seen = set()
    meetings: List[dict] = []
    documents: List[dict] = []
    for n in nodes:
        meta = n.node.metadata or {}
        source_type = meta.get("source_type") or "document"
        if source_type == "meeting":
            sid = meta.get("kb_meeting_id")
            key = ("meeting", sid)
            if sid and key not in seen:
                seen.add(key)
                meetings.append({"id": sid, "title": meta.get("title") or "", "date": meta.get("date")})
        else:
            sid = meta.get("kb_document_id")
            key = ("document", sid)
            if sid and key not in seen:
                seen.add(key)
                documents.append({"id": sid, "filename": meta.get("filename") or "", "date": meta.get("date")})
    return {"meetings": meetings, "documents": documents}


def format_context(nodes) -> str:
    parts = []
    for n in nodes:
        meta = n.node.metadata or {}
        name = meta.get("filename") or meta.get("title") or "unknown source"
        label = f"[{name} — {meta.get('location', 'unknown location')}]"
        parts.append(f"{label}\n{n.node.get_content()}")
    return "\n\n---\n\n".join(parts)


def citations_from(nodes) -> List[Citation]:
    seen = set()
    out: List[Citation] = []
    for n in nodes:
        meta = n.node.metadata or {}
        source_type = meta.get("source_type") or "document"
        source_id = meta.get("kb_meeting_id") if source_type == "meeting" else meta.get("kb_document_id")
        key = (source_id, meta.get("location"))
        if key in seen:
            continue
        seen.add(key)
        out.append(Citation(
            source_type=source_type,
            id=source_id or "",
            name=meta.get("filename") or meta.get("title") or "unknown source",
            location=meta.get("location"),
        ))
    return out


async def answer_question(question: str, *, meeting_ids: Optional[List[str]] = None,
                           document_ids: Optional[List[str]] = None, top_k: int = 5):
    """Returns (answer, citations, ambiguous_sources). `ambiguous_sources` is None except for
    the one new case this fixes: an UNSCOPED query whose relevant (post-filter_relevant) chunks
    span MORE than one distinct meeting/document. That used to fall straight through to Ollama,
    which synthesized one narrative mashing unrelated meetings together (e.g. "The Secure Token
    Kit... and confirming file existence for testing writing...") — real, reproduced bug, not
    theoretical. Ollama is never called in that case; the caller must turn this into the SAME
    "ambiguous" response shape scope.resolve_scope produces, so the existing, already-tested
    checkbox UI renders it — never a plain-text listing of candidates' summaries.

    With an explicit scope (meeting_ids/document_ids given), this check is skipped — the caller
    already deliberately chose those sources (even a multi-select), so citing all of them in one
    answer is correct, not something to re-litigate as ambiguous."""
    scoped = bool(meeting_ids or document_ids)
    nodes = retrieve(question, meeting_ids=meeting_ids, document_ids=document_ids, top_k=top_k)
    nodes = filter_relevant(nodes, scoped=scoped)
    if not nodes:
        return NOTHING_FOUND, [], None
    if not scoped:
        sources = distinct_sources(nodes)
        if len(sources["meetings"]) + len(sources["documents"]) > 1:
            return None, [], sources
    context = format_context(nodes)
    prompt = ANSWER_PROMPT.format(context=context, question=question)
    answer = await ollama_client.generate(prompt)
    return answer.strip(), citations_from(nodes), None
