"""Gets (or triggers generation of) a meeting's notes from notes-generation."""
import html as _html
import os
from datetime import datetime
from typing import Optional

import httpx

NOTES_SERVICE_URL = os.environ.get("NOTES_SERVICE_URL", "http://127.0.0.1:9104")


class NotesUnavailable(Exception):
    pass


async def get_or_generate_notes(platform: str, native_meeting_id: str, user_id: int) -> dict:
    base = NOTES_SERVICE_URL.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(f"{base}/notes/{native_meeting_id}")
            if r.status_code == 404:
                # Not generated yet — trigger it now (the on-demand path notes-generation exposes
                # for exactly this: "get, or trigger generation of, that meeting's notes").
                r = await client.post(
                    f"{base}/generate/{native_meeting_id}",
                    json={"platform": platform, "user_id": user_id},
                    timeout=180.0,  # generation calls Ollama; give it real headroom
                )
    except Exception as e:  # noqa: BLE001
        raise NotesUnavailable(f"notes-generation unreachable: {e}") from e
    if r.status_code != 200:
        raise NotesUnavailable(f"notes-generation returned {r.status_code}: {r.text[:300]}")
    return r.json()


def notes_to_email_body(notes: dict) -> str:
    """Markdown body — the notes-viewing UI page renders the same fields, so this stays a plain
    projection of NotesOut, not a second source of truth."""
    lines = [f"## Meeting notes\n", notes.get("summary", ""), ""]
    decisions = notes.get("decisions") or []
    if decisions:
        lines.append("### Decisions")
        lines += [f"- {d}" for d in decisions]
        lines.append("")
    action_items = notes.get("action_items") or []
    if action_items:
        lines.append("### Action items")
        for a in action_items:
            owner = a.get("owner")
            lines.append(f"- {a.get('item')}" + (f" — **{owner}**" if owner else ""))
    return "\n".join(lines)


def notes_to_email_html(notes: dict) -> str:
    """The same projection as notes_to_email_body, as clean HTML — Graph's sendMail renders
    contentType=HTML in Outlook's reading pane, which is what "a clean, readable email" means for
    the actual delivered artifact (a wall of markdown asterisks in plain text is not that)."""
    esc = _html.escape
    parts = [f"<p>{esc(notes.get('summary', '')).replace(chr(10), '<br>')}</p>"]
    decisions = notes.get("decisions") or []
    if decisions:
        parts.append("<h3>Decisions</h3><ul>" + "".join(f"<li>{esc(d)}</li>" for d in decisions) + "</ul>")
    action_items = notes.get("action_items") or []
    if action_items:
        items = []
        for a in action_items:
            owner = a.get("owner")
            item = esc(a.get("item", ""))
            items.append(f"<li>{item}" + (f" &mdash; <strong>{esc(owner)}</strong>" if owner else "") + "</li>")
        parts.append("<h3>Action items</h3><ul>" + "".join(items) + "</ul>")
    return (
        "<div style=\"font-family:sans-serif;font-size:14px;line-height:1.5;color:#1a1a1a\">"
        + "".join(parts) + "</div>"
    )


def _format_date(start_time: Optional[str]) -> str:
    if not start_time:
        return ""
    try:
        dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return ""


def build_subject(*, title: Optional[str], start_time: Optional[str], native_meeting_id: str) -> str:
    """"subject: meeting title + date" (task spec). Falls back to the native id when the meeting
    was never given a title, and drops the date segment when start_time is missing/unparseable —
    never raises, a subject line is never worth failing a send over."""
    name = title or native_meeting_id
    date = _format_date(start_time)
    return f"Meeting notes: {name} — {date}" if date else f"Meeting notes: {name}"
