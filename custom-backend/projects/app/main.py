"""projects — project data model and scoping logic.

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and of every
other custom-backend service — no shared imports, no shared process.

Built out so far: per-meeting Allow/Deny consent — the enforcement gate every downstream
custom-backend service (notes-generation, email-sender, ...) must check before acting on a
meeting's transcript. Project data model + membership scoping (this service's other stated
purpose) is still not built; see README.md.
"""
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import MeetingConsent
from .schemas import ConsentDecisionIn, ConsentStatusOut

app = FastAPI(title="projects")

Base.metadata.create_all(bind=engine)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "projects"}


def _status_out(meeting_id: str, row: MeetingConsent | None) -> ConsentStatusOut:
    if row is None:
        return ConsentStatusOut(meeting_id=meeting_id, status="needed")
    return ConsentStatusOut(
        meeting_id=meeting_id,
        status="granted" if row.decision == "allow" else "denied",
        user_id=row.user_id,
        decided_at=row.decided_at,
    )


@app.get("/consent/{meeting_id}", response_model=ConsentStatusOut)
def get_consent(meeting_id: str, db: Session = Depends(get_db)) -> ConsentStatusOut:
    row = db.get(MeetingConsent, meeting_id)
    return _status_out(meeting_id, row)


@app.post("/consent/{meeting_id}", response_model=ConsentStatusOut)
def set_consent(meeting_id: str, body: ConsentDecisionIn, db: Session = Depends(get_db)) -> ConsentStatusOut:
    row = db.get(MeetingConsent, meeting_id)
    if row is None:
        row = MeetingConsent(meeting_id=meeting_id, user_id=body.user_id, decision=body.decision)
        db.add(row)
    else:
        row.user_id = body.user_id
        row.decision = body.decision
        row.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return _status_out(meeting_id, row)


@app.get("/consent/{meeting_id}/gate")
def consent_gate(meeting_id: str, db: Session = Depends(get_db)) -> dict:
    """The enforcement gate: notes-generation/email-sender call this before acting on a
    meeting. 200 = proceed, 403 = do not proceed (no decision yet, or denied)."""
    row = db.get(MeetingConsent, meeting_id)
    if row is None or row.decision != "allow":
        raise HTTPException(status_code=403, detail=_status_out(meeting_id, row).model_dump(mode="json"))
    return {"meeting_id": meeting_id, "allowed": True}
