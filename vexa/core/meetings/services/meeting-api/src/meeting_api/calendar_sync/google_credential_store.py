"""Stores the one deployment-wide Google Calendar refresh token in the EXISTING
``platform_settings`` table (``key``/``value`` JSONB — already used for ``models``/
``transcription`` deployment config; see ``admin_api/schema/models.py::PlatformSetting``).

Deliberately NOT a new table/migration: ``platform_settings`` is schema-converged by admin-api's
``ensure_schema()`` against the SAME shared ``vexa`` Postgres meeting-api already connects to, so
reading/writing one more key needs no new model, no new migration — plain SQL against a table
that's already there. Mirrors ``custom-backend/email-sender``'s ``OAuthCredential`` row in
spirit (one secret, one deployment, never returned in any API response) without needing a new
table to get there.
"""
from __future__ import annotations

from typing import Optional

_KEY = "calendar_google_oauth"


async def get_refresh_token(session_factory) -> Optional[str]:
    """The stored refresh_token, or ``None`` when Google Calendar has never been connected."""
    from sqlalchemy import text

    async with session_factory() as db:
        row = (await db.execute(
            text("SELECT value FROM platform_settings WHERE key = :key"), {"key": _KEY},
        )).first()
    if row is None:
        return None
    value = row[0] or {}
    return value.get("refresh_token") if isinstance(value, dict) else None


async def store_refresh_token(session_factory, refresh_token: str) -> None:
    """Upsert — the one-time OAuth callback calls this exactly once per (re-)consent."""
    from sqlalchemy import text

    async with session_factory() as db:
        await db.execute(text("""
            INSERT INTO platform_settings (key, value, updated_at)
            VALUES (:key, jsonb_build_object('refresh_token', :token), now())
            ON CONFLICT (key) DO UPDATE SET value = jsonb_build_object('refresh_token', :token),
                                            updated_at = now()
        """), {"key": _KEY, "token": refresh_token})
        await db.commit()
