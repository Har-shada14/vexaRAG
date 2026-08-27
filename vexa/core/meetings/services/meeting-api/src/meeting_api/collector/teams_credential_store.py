"""Stores Microsoft Graph API credentials (access token) in the existing
``platform_settings`` table, mirroring the pattern used for Google Calendar.

Credentials are accessed by the post-meeting Teams speaker enrichment flow.
The token is obtained from:
  1. The user's OAuth refresh token (from NextAuth Azure AD)
  2. Or a deployment-wide service principal token (if configured)

This module handles storage/retrieval; actual token refresh is delegated to
the auth/token service (not implemented here — assumes tokens are pre-obtained).
"""
from __future__ import annotations

import logging
import os
from typing import Optional

log = logging.getLogger(__name__)

_TEAMS_KEY = "teams_graph_oauth"


async def get_access_token(session_factory) -> Optional[str]:
    """Retrieve the stored Microsoft Graph access token, or None if not configured."""
    from sqlalchemy import text

    async with session_factory() as db:
        row = (await db.execute(
            text("SELECT value FROM platform_settings WHERE key = :key"),
            {"key": _TEAMS_KEY},
        )).first()
    if row is None:
        return None
    value = row[0] or {}
    return value.get("access_token") if isinstance(value, dict) else None


async def store_access_token(session_factory, access_token: str) -> None:
    """Store or update the Microsoft Graph access token + tenant_id/client_id from environment."""
    from sqlalchemy import text

    async with session_factory() as db:
        # Store access_token; preserve existing refresh_token if present
        current = (await db.execute(
            text("SELECT value FROM platform_settings WHERE key = :key"),
            {"key": _TEAMS_KEY},
        )).first()
        refresh_token = None
        if current and current[0] and isinstance(current[0], dict):
            refresh_token = current[0].get("refresh_token")

        value = {"access_token": access_token}
        if refresh_token:
            value["refresh_token"] = refresh_token
        # Add tenant_id and client_id from environment (needed for enrichment)
        if tenant_id := os.getenv("AZURE_TENANT_ID"):
            value["tenant_id"] = tenant_id
        if client_id := os.getenv("AZURE_CLIENT_ID"):
            value["client_id"] = client_id
        # Add user_id for Graph API speaker enrichment (organizer's Azure AD ID)
        if user_id := os.getenv("AZURE_ADMIN_USER_ID"):
            value["user_id"] = user_id

        await db.execute(text("""
            INSERT INTO platform_settings (key, value, updated_at)
            VALUES (:key, CAST(:value AS JSONB), now())
            ON CONFLICT (key) DO UPDATE SET value = CAST(:value AS JSONB),
                                            updated_at = now()
        """), {"key": _TEAMS_KEY, "value": str(value).replace("'", '"')})
        await db.commit()


async def get_refresh_token(session_factory) -> Optional[str]:
    """Retrieve the stored Microsoft Graph refresh token, or None if not configured."""
    from sqlalchemy import text

    async with session_factory() as db:
        row = (await db.execute(
            text("SELECT value FROM platform_settings WHERE key = :key"),
            {"key": _TEAMS_KEY},
        )).first()
    if row is None:
        return None
    value = row[0] or {}
    return value.get("refresh_token") if isinstance(value, dict) else None


async def store_refresh_token(session_factory, refresh_token: str) -> None:
    """Store or update the Microsoft Graph refresh token."""
    from sqlalchemy import text

    async with session_factory() as db:
        # Store refresh_token; preserve existing access_token if present
        current = (await db.execute(
            text("SELECT value FROM platform_settings WHERE key = :key"),
            {"key": _TEAMS_KEY},
        )).first()
        access_token = None
        if current and current[0] and isinstance(current[0], dict):
            access_token = current[0].get("access_token")

        value = {"refresh_token": refresh_token}
        if access_token:
            value["access_token"] = access_token

        await db.execute(text("""
            INSERT INTO platform_settings (key, value, updated_at)
            VALUES (:key, CAST(:value AS JSONB), now())
            ON CONFLICT (key) DO UPDATE SET value = CAST(:value AS JSONB),
                                            updated_at = now()
        """), {"key": _TEAMS_KEY, "value": str(value).replace("'", '"')})
        await db.commit()


async def refresh_access_token(session_factory) -> Optional[str]:
    """Get a fresh access token using client credentials. Returns new access_token or None."""
    import json
    import httpx

    # Azure AD credentials from environment (set by deployment)
    client_id = os.getenv("AZURE_CLIENT_ID")
    client_secret = os.getenv("AZURE_CLIENT_SECRET")
    tenant_id = os.getenv("AZURE_TENANT_ID", "common")

    if not (client_id and client_secret):
        log.warning("AZURE_CLIENT_ID or AZURE_CLIENT_SECRET not configured — cannot get fresh token")
        return None

    # Microsoft token endpoint
    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(token_url, data={
                "client_id": client_id,
                "client_secret": client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            })

        if resp.status_code == 200:
            body = resp.json()
            new_access_token = body.get("access_token")

            if new_access_token:
                # Store the fresh access token
                await store_access_token(session_factory, new_access_token)
                log.info("Teams Graph token refreshed via client credentials")
                return new_access_token
        else:
            log.warning(f"Teams token refresh failed (status {resp.status_code}): {resp.text[:200]}")
            return None
    except Exception as e:
        log.exception(f"Teams token refresh error: {e}")
        return None
