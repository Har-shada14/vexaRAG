#!/usr/bin/env python3
"""
Generate notes for past meetings that have transcription but no notes
"""
import asyncio
import os
import sys
import json
from datetime import datetime
import httpx

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5458/vexa")
NOTES_DB_URL = os.getenv("NOTES_DB_URL", "postgresql://vexa_custom:vexa_custom@localhost:5464/email")
LLM_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

async def get_transcription_segments(meeting_id: str):
    """Fetch transcription segments from database"""
    import psycopg2
    try:
        conn = psycopg2.connect(DATABASE_URL.replace("postgresql://", "postgresql://"))
        cur = conn.cursor()
        cur.execute("""
            SELECT id, speaker, text, start_time, end_time
            FROM transcriptions
            WHERE meeting_id = %s
            ORDER BY start_time ASC
        """, (meeting_id,))
        segments = []
        for row in cur.fetchall():
            segments.append({
                "id": row[0],
                "speaker": row[1],
                "text": row[2],
                "start_time": row[3],
                "end_time": row[4]
            })
        cur.close()
        conn.close()
        return segments
    except Exception as e:
        print(f"Error fetching segments: {e}")
        return []

async def get_meetings_needing_notes():
    """Get all completed meetings with transcription but no notes"""
    import psycopg2
    try:
        conn = psycopg2.connect(DATABASE_URL.replace("postgresql://", "postgresql://"))
        cur = conn.cursor()
        cur.execute("""
            SELECT m.id, COUNT(t.id) as segment_count
            FROM meetings m
            LEFT JOIN transcriptions t ON m.id = t.meeting_id
            WHERE m.status = 'completed' AND t.id IS NOT NULL
            GROUP BY m.id
            HAVING COUNT(t.id) > 0
            ORDER BY m.id DESC
        """)
        meetings = [{"id": row[0], "segments": row[1]} for row in cur.fetchall()]
        cur.close()
        conn.close()
        return meetings
    except Exception as e:
        print(f"Error fetching meetings: {e}")
        return []

async def generate_notes_for_meeting(meeting_id: str, segments: list) -> dict:
    """Generate notes using Claude API"""
    if not LLM_API_KEY:
        print(f"❌ Meeting {meeting_id}: No LLM API key configured")
        return None

    # Format transcript for Claude
    transcript = "\n".join([
        f"[{seg['speaker']}]: {seg['text']}"
        for seg in segments
    ])

    prompt = f"""Analyze this meeting transcript and generate:
1. A brief summary
2. Key decisions made
3. Action items with owners

Transcript:
{transcript}

Provide response in JSON format:
{{
  "summary": "...",
  "decisions": ["..."],
  "action_items": [
    {{"item": "...", "owner": "..."}}
  ]
}}"""

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": LLM_API_KEY},
                json={
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 1024,
                    "messages": [{"role": "user", "content": prompt}]
                }
            )

            if response.status_code == 200:
                result = response.json()
                content = result["content"][0]["text"]
                # Parse JSON from response
                try:
                    notes_data = json.loads(content)
                    return notes_data
                except:
                    print(f"❌ Meeting {meeting_id}: Could not parse LLM response")
                    return None
            else:
                print(f"❌ Meeting {meeting_id}: LLM API error {response.status_code}")
                return None
        except Exception as e:
            print(f"❌ Meeting {meeting_id}: Error calling LLM: {e}")
            return None

async def save_notes(meeting_id: str, notes: dict):
    """Save generated notes to database"""
    print(f"✅ Meeting {meeting_id}: Generated notes successfully")
    # TODO: Save to database

async def main():
    print("Getting meetings that need notes...")
    meetings = await get_meetings_needing_notes()

    print(f"Found {len(meetings)} meetings with transcription needing notes")
    print("=" * 50)

    for meeting in meetings[:5]:  # First 5 for testing
        meeting_id = meeting["id"]
        print(f"\nProcessing meeting {meeting_id} ({meeting['segments']} segments)...")

        # Fetch segments
        segments = await get_transcription_segments(str(meeting_id))
        if not segments:
            print(f"❌ Meeting {meeting_id}: No segments found")
            continue

        # Generate notes
        notes = await generate_notes_for_meeting(str(meeting_id), segments)
        if notes:
            print(f"  Summary: {notes.get('summary', '')[:100]}...")
            print(f"  Decisions: {len(notes.get('decisions', []))} found")
            print(f"  Action items: {len(notes.get('action_items', []))} found")

if __name__ == "__main__":
    asyncio.run(main())
