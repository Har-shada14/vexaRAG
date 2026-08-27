"""Microsoft Graph API client for Teams speaker diarization.

Fetches official Teams meeting transcripts from Microsoft Graph and extracts
speaker names directly from the transcript content (not from separate metadata).
Teams transcripts include speaker names as turn prefixes in the content.

PERMISSION: `Calls.ReadTranscripts` (delegated) or `OnlineMeetingTranscript.Read.All` (application)

GRAPH API:
  GET /v1.0/chats/{chatId}/transcripts — list transcripts (returns metadata with content/contentUrl)
  Content format: HTML or plain text with speaker turns like "Rahul: [timestamp] text"
"""
from __future__ import annotations

import logging
import re
from typing import Optional

import aiohttp

logger = logging.getLogger(__name__)


async def fetch_teams_transcript(access_token: str, chat_id: str, user_id: Optional[str] = None) -> Optional[dict]:
    """Fetch the latest Teams transcript from Microsoft Graph.

    Tries multiple endpoints:
      1. /users/{userId}/onlineMeetings/{meetingId}/transcripts (if user_id available)
      2. /chats/{chatId}/transcripts (if chat_id is actual Teams chat ID, not meeting ID)

    Returns the transcript metadata object (contains 'content' or 'contentUrl' with the actual transcript).
    """
    if not access_token or not chat_id:
        return None

    try:
        async with aiohttp.ClientSession() as session:
            # ONLY use user-based endpoint with client credentials
            # (chat-based endpoint requires actual chat ID, not meeting ID — different format)
            if not user_id:
                logger.warning(f"No user_id for meeting {chat_id} - cannot use Graph API endpoint")
                return None

            url = f"https://graph.microsoft.com/v1.0/users/{user_id}/onlineMeetings/{chat_id}/transcripts"

            logger.debug(f"[DIAG:graph_url] Calling endpoint: {url}")
            async with session.get(
                url,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status == 401:
                    logger.warning("Teams transcript auth failed (401) — token expired or invalid")
                    return None
                if resp.status >= 400:
                    text = await resp.text()
                    logger.warning(f"[DIAG:graph_error] {resp.status} from endpoint - {text[:300]}")
                    return None

                data = await resp.json()
                logger.debug(f"[DIAG:graph_response] Raw API response keys: {list(data.keys())}")
                transcripts = data.get("value", [])
                if not transcripts:
                    logger.warning(f"[DIAG:graph_response] No transcripts found in response")
                    return None

                latest = max(transcripts, key=lambda t: t.get("createdDateTime", ""))
                logger.debug(f"[DIAG:graph_transcript] Latest transcript fields: {list(latest.keys())}")
                logger.debug(f"[DIAG:graph_transcript] Has 'content': {'content' in latest}, Has 'contentUrl': {'contentUrl' in latest}")
                logger.info(f"[DIAG:graph_success] Successfully fetched Teams transcript for meeting {chat_id}")
                # Return most recent
                return latest

    except aiohttp.ClientError as e:
        logger.warning(f"Network error fetching Teams transcript: {e}")
        return None
    except Exception as e:
        logger.error(f"Error fetching Teams transcript: {e}", exc_info=False)
        return None


def extract_speakers_from_transcript_content(content: str) -> set[str]:
    """Extract unique speaker names from transcript content.

    Teams transcript content format (observed):
        "Rahul Sharma: [00:15] Hello everyone
         Priya Nair: [00:20] Hi Rahul..."

    Returns set of unique speaker names found in the content.
    """
    if not content:
        return set()

    # Match "Name: [timestamp]" pattern at line starts
    # This is the standard Teams transcript format
    pattern = r"^([A-Za-z\s\-'\.]+):\s*\[\d{2}:\d{2}\]"

    speakers = set()
    for line in content.split("\n"):
        match = re.match(pattern, line.strip())
        if match:
            name = match.group(1).strip()
            if name and len(name) < 100:  # sanity check
                speakers.add(name)

    return speakers


def extract_speaker_turns_with_times(content: str) -> list[tuple[str, float]]:
    """Extract (speaker_name, time_seconds) from transcript lines in order.

    Parses "Rahul Sharma: [00:15] Hello" to (Rahul Sharma, 15.0).
    Returns ordered list of speaker turns for timestamp-based segment matching.
    """
    if not content:
        return []

    pattern = r"^([A-Za-z\s\-'\.]+):\s*\[(\d{2}):(\d{2})\]"
    turns = []

    for line in content.split("\n"):
        match = re.match(pattern, line.strip())
        if match:
            name = match.group(1).strip()
            minutes = int(match.group(2))
            seconds = int(match.group(3))
            time_sec = minutes * 60.0 + seconds

            if name and len(name) < 100:
                turns.append((name, time_sec))

    return turns


async def enrich_segments_with_graph(
    segments: list[dict],
    access_token: str,
    chat_id: str,
    meeting_start_epoch: float | None = None,
    user_id: Optional[str] = None,
) -> int:
    """Enrich segments with official speaker names from Teams transcript.

    Fetches the official transcript, extracts official speaker names from the
    content, and updates segments with exact matches and timestamp-based alignment.

    TIMESTAMP ALIGNMENT: Graph API provides relative times [MM:SS] from meeting start.
    DB segments have epoch timestamps. meeting_start_epoch converts relative → epoch.

    Args:
        segments: List of segment dicts (modified in-place)
        access_token: Graph API bearer token
        chat_id: Teams chat/meeting ID  (meeting ID or chat ID)
        meeting_start_epoch: Meeting start time (epoch seconds) for timestamp conversion
        user_id: Azure AD user ID for meeting organizer (enables /users/{id}/onlineMeetings endpoint)

    Returns:
        Count of segments updated
    """
    if not segments or not access_token or not chat_id:
        return 0

    # Fetch transcript metadata (try meeting endpoint first if we have user_id)
    transcript = await fetch_teams_transcript(access_token, chat_id, user_id)
    if not transcript:
        logger.debug(f"No transcript available for {chat_id}")
        return 0

    # Extract official speaker names from content
    content = transcript.get("content", "")

    # If no direct content, try contentUrl (Graph API might return URL instead)
    if not content and transcript.get("contentUrl"):
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    transcript["contentUrl"],
                    headers={"Authorization": f"Bearer {access_token}"},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status == 200:
                        content = await resp.text()
                        logger.debug(f"[DIAG:graph_content] Fetched content from contentUrl, length={len(content)}")
                    else:
                        logger.warning(f"Failed to fetch transcript from contentUrl (status {resp.status})")
        except Exception as e:
            logger.warning(f"Error fetching transcript from contentUrl: {e}")

    if not content:
        logger.debug(f"Transcript has no content for {chat_id} (tried both 'content' and 'contentUrl')")
        return 0

    official_speakers = extract_speakers_from_transcript_content(content)
    if not official_speakers:
        logger.info(f"No speakers found in transcript for {chat_id}")
        return 0

    # Get ordered speaker turns with timestamps for "Speaker" segment matching.
    # Graph API timestamps are RELATIVE (meeting start = 0). Convert to epoch if possible.
    speaker_turns_relative = extract_speaker_turns_with_times(content)
    speaker_turns = speaker_turns_relative
    if meeting_start_epoch and speaker_turns_relative:
        # Convert relative times to epoch times
        speaker_turns = [
            (name, meeting_start_epoch + rel_time)
            for name, rel_time in speaker_turns_relative
        ]
        logger.info(f"[DIAG:graph_convert] meeting_start={meeting_start_epoch} converted_turns={len(speaker_turns)} examples={[(name, turn_time) for name, turn_time in speaker_turns[:3]]}")
        logger.debug(f"Converted {len(speaker_turns)} Graph speaker turns from relative to epoch times")

    enriched_count = 0

    for segment in segments:
        old_name = segment.get("speaker", "").strip()
        if not old_name:
            continue

        # Strategy 1: Exact or case-insensitive match with official speakers
        matched = False
        for official in official_speakers:
            if old_name == official or old_name.lower() == official.lower():
                if old_name != official:
                    segment["speaker"] = official
                    enriched_count += 1
                    logger.info(f"[DIAG:enrichment_match] segment_id={segment['segment_id']} old_speaker={old_name} matched_speaker={official} (exact_match)")
                matched = True
                break

        if matched:
            continue

        # Strategy 2: Timestamp-based match for generic "Speaker" segments
        # Try to identify WHO this speaker is by matching timestamp with speaker turns
        if old_name == "Speaker" and speaker_turns:
            seg_time = segment.get("start_time", 0)
            # Find the CLOSEST speaker turn at or before segment start time
            # Within reasonable tolerance for STT chunking and timing variance
            best_match = None
            best_lag = float('inf')

            for speaker_name, turn_time in speaker_turns:
                lag = seg_time - turn_time
                # Speaker must have turned on at or before segment; lag <= 15s to account for processing delays
                if 0 <= lag <= 15 and lag < best_lag:
                    best_match = speaker_name
                    best_lag = lag

            if best_match:
                segment["speaker"] = best_match
                enriched_count += 1
                logger.info(f"[DIAG:enrichment_match] segment_id={segment['segment_id']} old_speaker=Speaker matched_speaker={best_match} lag={best_lag:.1f}s")

    if enriched_count > 0:
        logger.info(f"Enriched {enriched_count} segments with official speakers from Teams")

    return enriched_count
