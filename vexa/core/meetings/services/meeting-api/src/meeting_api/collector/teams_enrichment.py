"""Teams speaker enrichment — integrates Graph API transcript names into the collector.

When a Teams meeting completes, this module:
  1. Fetches the official transcript from Microsoft Graph
  2. Extracts official speaker names
  3. Enriches captured segments with authoritative names
  4. Persists enriched segments back to the database

The access token is stored in platform_settings table (teams_credential_store.py).
This module is called by the lifecycle handler when meetings transition to COMPLETED.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import aiohttp

from .teams_graph import enrich_segments_with_graph, fetch_teams_transcript
from .teams_credential_store import get_access_token, refresh_access_token

logger = logging.getLogger(__name__)


async def _get_azure_ad_user_id(session_factory, token: str) -> Optional[str]:
    """Get the Azure AD user ID for Graph API enrichment.

    Since /me endpoint requires delegated auth (not client credentials),
    we get the user_id from platform_settings instead (captured during initial setup).
    """
    from sqlalchemy import text

    try:
        async with session_factory() as db:
            row = await db.execute(
                text("SELECT value FROM platform_settings WHERE key = :key"),
                {"key": "teams_graph_oauth"},
            )
            result = row.first()
            if result and result[0] and isinstance(result[0], dict):
                stored = result[0]
                # Try to get stored user_id
                user_id = stored.get("user_id") or os.getenv("AZURE_ADMIN_USER_ID")
                if user_id:
                    logger.info(f"[ENRICHMENT] Using Azure AD user ID: {user_id}")
                    return user_id
                else:
                    logger.warning(f"[ENRICHMENT:ERROR] No user_id in platform_settings or AZURE_ADMIN_USER_ID env var")
                    return None
    except Exception as e:
        logger.warning(f"[ENRICHMENT:ERROR] Exception getting user ID from settings: {e}")
    return None


async def enrich_meeting_segments(
    session_factory,
    meeting_id: int,
    platform: str,
    native_meeting_id: Optional[str],
) -> int:
    """Enrich a Teams meeting's segments with official speaker names from Graph.

    Called when a Teams meeting completes:
      1. Fetch the Microsoft Graph access token from platform_settings
      2. Get the meeting organizer's user ID (from DB or config)
      3. Call Graph API to get the official transcript
      4. Extract official speaker names
      5. Update segments in DB with authoritative names
      6. Log the enrichment

    Args:
        session_factory: SQLAlchemy async session factory
        meeting_id: internal meeting DB ID
        platform: platform string (must be "teams")
        native_meeting_id: Teams meeting ID

    Returns:
        Number of segments enriched
    """
    if platform != "teams" or not native_meeting_id:
        logger.info(f"[ENRICHMENT] Skipping: platform={platform}, native_id={native_meeting_id}")
        return 0

    logger.info(f"[ENRICHMENT] Starting enrichment for meeting {meeting_id}, native_id={native_meeting_id}")

    # Get the stored Graph token; attempt refresh if needed
    token = await get_access_token(session_factory)
    if not token:
        logger.warning(f"[ENRICHMENT] No Graph token for meeting {meeting_id} — skipping enrichment")
        return 0

    logger.info(f"[ENRICHMENT] Got token, refreshing...")

    # Auto-refresh expired token using refresh_token
    refreshed_token = await refresh_access_token(session_factory)
    if refreshed_token:
        token = refreshed_token
        logger.debug(f"Teams Graph token refreshed for meeting {meeting_id}")
    else:
        logger.debug(f"Token refresh skipped/failed for meeting {meeting_id} — using existing token")

    # Get the meeting organizer's Azure AD user ID (needed for Graph API endpoint)
    # Try: environment variable → platform_settings → skip enrichment
    user_id_for_graph = os.getenv("AZURE_ADMIN_USER_ID")
    if not user_id_for_graph:
        user_id_for_graph = await _get_azure_ad_user_id(session_factory, token)

    if not user_id_for_graph:
        logger.warning(f"[ENRICHMENT] No user_id available - cannot fetch Teams transcript for meeting {meeting_id}")
        logger.info(f"[ENRICHMENT:HELP] Set AZURE_ADMIN_USER_ID environment variable with organizer's Azure AD object ID")
        return 0

    logger.info(f"[ENRICHMENT] Using Azure AD user ID: {user_id_for_graph}")

    from sqlalchemy import text

    try:
        async with session_factory() as db:
            # Fetch all segments + meeting start time for timestamp conversion
            rows = await db.execute(
                text("""
                    SELECT t.id, t.meeting_id, t.segment_id, t.speaker, t.text, t.start_time, t.end_time,
                           m.start_time as meeting_start_time
                    FROM transcriptions t
                    JOIN meetings m ON t.meeting_id = m.id
                    WHERE t.meeting_id = :meeting_id
                    ORDER BY t.start_time ASC
                """),
                {"meeting_id": meeting_id},
            )
            rows_list = rows.all()
            segments = [dict(row._mapping) for row in rows_list]

            if not segments:
                logger.debug(f"No segments for meeting {meeting_id}")
                return 0

            # Extract meeting start time (epoch seconds) from first segment row
            meeting_start_epoch = None
            if rows_list and rows_list[0]:
                meeting_start_epoch = rows_list[0]._mapping.get("meeting_start_time")

            if not meeting_start_epoch:
                logger.debug(f"No meeting start time for meeting {meeting_id} — skipping enrichment")
                return 0

            # Enrich with Graph data (pass meeting start time and user ID for correct endpoint)
            enriched_count = await enrich_segments_with_graph(
                segments=segments,
                access_token=token,
                chat_id=native_meeting_id,
                meeting_start_epoch=meeting_start_epoch,
                user_id=user_id_for_graph,
            )

            # Persist updates to DB
            if enriched_count > 0:
                for segment in segments:
                    if segment.get("speaker"):
                        await db.execute(
                            text("""
                                UPDATE transcriptions
                                SET speaker = :speaker
                                WHERE id = :id
                            """),
                            {"speaker": segment["speaker"], "id": segment["id"]},
                        )
                await db.commit()
                sample_segments = [(s['segment_id'], s['speaker'], s.get('start_time')) for s in segments[:5]]
                logger.info(f"[DIAG:db_write] enriched_count={enriched_count} total_segments={len(segments)} sample={sample_segments}")
                logger.info(f"Enriched {enriched_count}/{len(segments)} segments for meeting {meeting_id}")

            return enriched_count

    except Exception as e:
        logger.error(f"Teams enrichment error for meeting {meeting_id}: {e}", exc_info=True)
        return 0
