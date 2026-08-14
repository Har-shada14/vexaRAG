"""Detects a document-generation intent in a chat message, drafts markdown via Ollama using
RAG context (higher top_k than plain chat), and converts to .docx (default), .pdf, or .xlsx
only when the user's message explicitly names that format.

INTENT DETECTION — real bug found and fixed here, not a one-off patch: a plain keyword/regex
check ("generate" and "document" both present, within a few words of each other) cannot tell
"generate a document" apart from "do NOT generate any document" — it has no concept of negation
or qualifiers ("do not", "don't", "no need to", "not yet", "just tell me here"), because it never
looks at what the sentence actually MEANS, only whether certain words appear. Reproduced live:
"do not generate any document yet, just tell me here" still matched, because "generate" and
"document" are both present. Fixed with a two-stage check: a cheap, deliberately PERMISSIVE
keyword pre-filter (`_mentions_generation_vocabulary`) that only decides whether to bother asking
at all — costing zero Ollama round-trips on the vast majority of ordinary chat messages that
contain no generation-flavored language whatsoever, same cost-consciousness scope.py's own
docstring already establishes for not making every message an LLM call — followed by a REAL
Ollama classification of the full sentence (`detect_generation_intent`, now async) whenever that
pre-filter doesn't rule it out. The keyword hit only ever decides whether to ask; it never again
decides the answer — that is what actually fixes the bug, and is the general pattern to reuse
anywhere else in this pipeline a "keyword present -> act" decision would have the same weakness."""
import os
import re
from typing import List, Optional

from . import ollama_client
from .rag import NOTHING_FOUND, citations_from, distinct_sources, filter_relevant, format_context
from .vector_store import retrieve

# Pre-filter ONLY (see module docstring) — deliberately broad/permissive, not proximity-based:
# a false positive here just costs one extra (cheap, correctly-NO) Ollama classification call; a
# false negative would skip asking Ollama entirely on a real generation request, which is the
# actual failure mode to avoid. Real intent (including negation) is decided below, by Ollama.
_GEN_VERB_RE = re.compile(r"\b(?:create|generate|write|draft|make|produce|put together)\b", re.IGNORECASE)
_DOC_NOUN_RE = re.compile(r"\b(?:docs?|documents?|pdf|docx|xlsx|spreadsheet)\b", re.IGNORECASE)

GENERATION_INTENT_PROMPT = """Decide whether the user is asking you to CREATE/GENERATE a new \
document file right now.

Read the ENTIRE message — including any negation ("do not", "don't", "no need to", "not yet", \
"just tell me here") or qualifiers that reverse or limit an otherwise document-sounding request. \
A message that mentions "document" or "generate" but explicitly declines, defers, or does not \
ask for document creation is NOT a generation request — answer NO for those. Only answer YES if \
the user is clearly asking for an actual document/file to be produced right now.

MESSAGE:
\"\"\"
{message}
\"\"\"

Respond with ONLY one word, exactly "YES" or "NO" — no punctuation, no explanation."""

# docx is the default output — only pdf/xlsx are hint-detected; anything else falls through to docx.
FORMAT_HINTS = {"pdf": ["pdf"], "xlsx": ["xlsx", "excel", "spreadsheet"]}

GEN_DIR = os.environ.get("KB_GENERATED_DIR", os.path.join(os.path.dirname(__file__), "..", "generated"))
os.makedirs(GEN_DIR, exist_ok=True)

TITLE_PROMPT = """Give a short, specific title (1 to 3 words) that captures the main topic of the \
document below — the kind of title someone would put on a file to recognize it later at a \
glance (e.g. "Budget Summary", "Vendor Contract Recap"). Base it ONLY on what the document below \
actually says — same guardrail as the document's own content: never invent a topic, and never \
fall back to a generic placeholder like "Document" or "Summary" unless that genuinely is the \
only topic present. Respond with ONLY the title itself — no punctuation, no quotation marks, no \
explanation, nothing before or after it.

DOCUMENT:
{content}

TITLE:
"""

DRAFT_PROMPT = """The context below has ALREADY been correctly identified as what the request \
is about — do not comment on whether it's the right meeting/document, and ignore any date or \
meeting/document description in the request once you're past understanding what to draft;
it was only there to help find this context, not something to verify against the text. Using \
ONLY the context below, draft the content as clean, well-structured Markdown (headings, bullet \
points where useful). The context is the ONLY knowledge you have access to — do not add facts \
from your own training, even ones that seem obviously true.

CONTEXT:
{context}

REQUEST:
{request}

MARKDOWN DOCUMENT:
"""


def _mentions_generation_vocabulary(message: str) -> bool:
    """The pre-filter gate ONLY — see module docstring. True if the message contains BOTH a
    generation verb and a document-flavored noun ANYWHERE in it (no proximity requirement,
    unlike the old regex this replaces — proximity was never what caused the bug; negation-
    blindness was, and this function makes no claim about intent at all, just whether it's worth
    asking)."""
    return bool(_GEN_VERB_RE.search(message) and _DOC_NOUN_RE.search(message))


async def detect_generation_intent(message: str) -> bool:
    """Whether the user is asking, right now, for a document file to be generated — a real
    classification of the full sentence's meaning, not a keyword check. See module docstring for
    the bug this fixes and why the cheap pre-filter below still runs first."""
    if not _mentions_generation_vocabulary(message):
        return False
    raw = await ollama_client.generate(GENERATION_INTENT_PROMPT.format(message=message))
    return raw.strip().upper().startswith("YES")


def detect_format(message: str) -> str:
    low = message.lower()
    for fmt, hints in FORMAT_HINTS.items():
        if any(h in low for h in hints):
            return fmt
    return "docx"


async def draft_markdown(request: str, *, meeting_ids: Optional[List[str]] = None,
                          document_ids: Optional[List[str]] = None, top_k: int = 10):
    """Returns (markdown_or_none, citations, ambiguous_sources). `markdown_or_none` is
    NOTHING_FOUND (never real markdown, Ollama never called) when nothing relevant was found for
    the resolved scope at all — same hard guardrail as rag.answer_question, not just a prompt
    instruction the model could ignore.

    `ambiguous_sources` is non-None in the OTHER real bug found here: an UNSCOPED request whose
    relevant chunks span more than one distinct meeting/document used to be handed to Ollama as
    one mashed-together context, silently drafting a document that blended an unrelated source
    in (reproduced: a request to summarize a just-uploaded audio recording also pulled in an
    unrelated System_Architecture_Overview.docx chunk that happened to clear the relevance
    filter, and Ollama wove both into one draft). rag.answer_question already had exactly this
    guardrail for the plain Q&A path — this was simply never applied to the drafting path too.
    Fixed by reusing the identical check, not inventing a new one: refuse to draft and let the
    caller ask the user to disambiguate first, the same way the plain-answer path already does."""
    scoped = bool(meeting_ids or document_ids)
    nodes = retrieve(request, meeting_ids=meeting_ids, document_ids=document_ids, top_k=top_k)
    nodes = filter_relevant(nodes, scoped=scoped)
    if not nodes:
        return NOTHING_FOUND, [], None
    if not scoped:
        sources = distinct_sources(nodes)
        if len(sources["meetings"]) + len(sources["documents"]) > 1:
            return None, [], sources
    context = format_context(nodes)
    prompt = DRAFT_PROMPT.format(context=context, request=request)
    md = await ollama_client.generate(prompt)
    return md.strip(), citations_from(nodes), None


async def generate_title(markdown_text: str) -> str:
    """A short (1-3 word), content-grounded filename base — "Budget_Summary", not
    "generated_document" or the drafted request's own slugified text (the previous behavior).
    Grounded in the DRAFTED markdown itself, which was already produced under the same
    context-only guardrail draft_markdown enforces — using it as the title's source extends that
    same grounding, rather than asking Ollama to invent a topic independently. Capped at 4000
    chars: a title doesn't need the whole document, and a shorter prompt is a faster/cheaper call."""
    prompt = TITLE_PROMPT.format(content=markdown_text[:4000])
    raw = await ollama_client.generate(prompt)
    return _title_to_filename_base(raw)


def _title_to_filename_base(raw_title: str) -> str:
    """"Budget Summary" (or a messier "**Budget Summary**\n" the model might still emit despite
    the prompt) -> "Budget_Summary". Words-only extraction sidesteps punctuation/quotes entirely
    rather than trying to strip every possible wrapper; capped at 4 words as a guard in case the
    model ignores the "1 to 3 words" instruction, since this is a filename, not a sentence."""
    words = re.findall(r"[A-Za-z0-9]+", raw_title)[:4]
    if not words:
        return "Generated_Document"
    return "_".join(w.capitalize() for w in words)[:60]


def markdown_to_docx(markdown_text: str, out_path: str) -> None:
    import docx

    d = docx.Document()
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if not stripped:
            d.add_paragraph("")
        elif re.fullmatch(r"[=\-]{3,}", stripped):
            continue  # a setext heading's underline — decorative only, the text line already rendered
        elif stripped.startswith("### "):
            _add_inline_runs(d.add_heading("", level=3), stripped[4:])
        elif stripped.startswith("## "):
            _add_inline_runs(d.add_heading("", level=2), stripped[3:])
        elif stripped.startswith("# "):
            _add_inline_runs(d.add_heading("", level=1), stripped[2:])
        elif stripped.startswith(("- ", "* ")):
            _add_inline_runs(d.add_paragraph(style="List Bullet"), stripped[2:])
        else:
            _add_inline_runs(d.add_paragraph(), stripped)
    d.save(out_path)


def _add_inline_runs(paragraph, text: str) -> None:
    """Splits on **bold** markers and adds real bold runs instead of leaving literal asterisks
    in the output — the model reliably emits inline markdown bold even when asked for plain
    structure, so this is not optional cosmetic polish, it's what "real, readable .docx" means."""
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not part:
            continue
        run = paragraph.add_run(part)
        run.bold = i % 2 == 1  # odd-indexed parts are the captured **...** groups


def markdown_to_pdf(markdown_text: str, out_path: str) -> None:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(out_path, pagesize=LETTER)
    story = []
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 8))
        elif stripped.startswith("### "):
            story.append(Paragraph(stripped[4:], styles["Heading3"]))
        elif stripped.startswith("## "):
            story.append(Paragraph(stripped[3:], styles["Heading2"]))
        elif stripped.startswith("# "):
            story.append(Paragraph(stripped[2:], styles["Title"]))
        else:
            story.append(Paragraph(stripped, styles["BodyText"]))
    doc.build(story)


def markdown_to_xlsx(markdown_text: str, out_path: str) -> None:
    # Freeform markdown has no guaranteed tabular structure — one row per non-empty line is
    # the honest degenerate case for a "make this a spreadsheet" request.
    import pandas as pd

    rows = [line.strip() for line in markdown_text.splitlines() if line.strip()]
    pd.DataFrame({"content": rows}).to_excel(out_path, index=False)


CONVERTERS = {"docx": markdown_to_docx, "pdf": markdown_to_pdf, "xlsx": markdown_to_xlsx}


def generate_file(markdown_text: str, fmt: str, *, filename_base: str) -> str:
    """Writes the converted file to GEN_DIR, returns its filename (not full path). `filename_base`
    is the already-Ollama-generated short title (see generate_title) — "Budget_Summary", not a
    slugified copy of the original chat request. Collision-avoidance only, no random suffix in
    the common case: the examples this was specified against ("Budget_Summary.docx") have none,
    so a request-under-request-under-random-hex name would fail that bar even though it's
    technically unique. A real collision (two documents landing on the same short title) gets a
    plain numeric suffix instead."""
    filename = f"{filename_base}.{fmt}"
    path = os.path.join(GEN_DIR, filename)
    n = 2
    while os.path.exists(path):
        filename = f"{filename_base}_{n}.{fmt}"
        path = os.path.join(GEN_DIR, filename)
        n += 1
    CONVERTERS[fmt](markdown_text, path)
    return filename
