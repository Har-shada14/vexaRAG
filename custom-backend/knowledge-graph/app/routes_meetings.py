"""Routes to fetch REAL meeting data from notes-generation database."""
from fastapi import APIRouter, Depends, HTTPException, Query, Header
from sqlalchemy.orm import Session
from typing import Optional, List
from .db import get_db
from .jwt_utils import verify_token, extract_token_from_header
import requests
import json

router = APIRouter(prefix="/api/meetings", tags=["meetings"])

# Notes-generation database connection string (same as knowledge-graph)
NOTES_DB_URL = "postgresql://user:password@localhost/notes"  # Will be environment variable

def get_notes_db():
    """Get connection to notes-generation database."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import os

    db_url = os.getenv("NOTES_DATABASE_URL", "postgresql://user:password@localhost/notes")
    engine = create_engine(db_url)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


@router.get("/")
async def get_real_meetings(
    limit: int = Query(10),
    authorization: Optional[str] = Query(None),
    x_authorization: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db)
):
    """
    Fetch REAL meetings from notes-generation database.
    Returns actual meeting data with summaries, decisions, action items.
    """
    auth_value = authorization or x_authorization
    token = extract_token_from_header(auth_value)
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        # Import models from notes-generation
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import sessionmaker
        import os

        notes_db_url = os.getenv("NOTES_DATABASE_URL")
        if not notes_db_url:
            raise HTTPException(status_code=500, detail="Notes database not configured")

        engine = create_engine(notes_db_url)
        NotesSession = sessionmaker(bind=engine)
        notes_db = NotesSession()

        # Query real meetings from meeting_notes table
        query = f"""
            SELECT meeting_id, platform, summary, decisions, action_items,
                   model_used, generated_at
            FROM meeting_notes
            ORDER BY generated_at DESC
            LIMIT {limit}
        """

        result = notes_db.execute(text(query))
        meetings = []

        for row in result:
            meeting = {
                "meeting_id": row[0],
                "platform": row[1],
                "summary": row[2],
                "decisions": json.loads(row[3]) if isinstance(row[3], str) else row[3],
                "action_items": json.loads(row[4]) if isinstance(row[4], str) else row[4],
                "model_used": row[5],
                "generated_at": row[6].isoformat() if row[6] else None,
            }
            meetings.append(meeting)

        notes_db.close()

        return {
            "count": len(meetings),
            "meetings": meetings,
            "user_department": token_data.department_id
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching meetings: {str(e)}")


@router.get("/{meeting_id}")
async def get_meeting_details(
    meeting_id: str,
    authorization: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get REAL meeting details including transcript summary, decisions, action items.
    """
    token = extract_token_from_header(authorization)
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import sessionmaker
        import os

        notes_db_url = os.getenv("NOTES_DATABASE_URL")
        engine = create_engine(notes_db_url)
        NotesSession = sessionmaker(bind=engine)
        notes_db = NotesSession()

        query = f"""
            SELECT meeting_id, platform, summary, decisions, action_items,
                   model_used, generated_at, raw_response
            FROM meeting_notes
            WHERE meeting_id = '{meeting_id}'
        """

        result = notes_db.execute(text(query))
        row = result.first()

        if not row:
            raise HTTPException(status_code=404, detail="Meeting not found")

        meeting_detail = {
            "meeting_id": row[0],
            "platform": row[1],
            "summary": row[2],
            "decisions": json.loads(row[3]) if isinstance(row[3], str) else row[3],
            "action_items": json.loads(row[4]) if isinstance(row[4], str) else row[4],
            "model_used": row[5],
            "generated_at": row[6].isoformat() if row[6] else None,
            "raw_response": row[7]
        }

        notes_db.close()

        return meeting_detail

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching meeting: {str(e)}")


@router.get("/{meeting_id}/transcript")
async def get_meeting_transcript(
    meeting_id: str,
    authorization: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get REAL meeting transcript/summary with all extracted data.
    """
    token = extract_token_from_header(authorization)
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import sessionmaker
        import os

        notes_db_url = os.getenv("NOTES_DATABASE_URL")
        engine = create_engine(notes_db_url)
        NotesSession = sessionmaker(bind=engine)
        notes_db = NotesSession()

        query = f"""
            SELECT summary
            FROM meeting_notes
            WHERE meeting_id = '{meeting_id}'
        """

        result = notes_db.execute(text(query))
        row = result.first()

        if not row:
            raise HTTPException(status_code=404, detail="Transcript not found")

        notes_db.close()

        return {
            "meeting_id": meeting_id,
            "transcript": row[0]
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching transcript: {str(e)}")
