"""Emergency cleanup endpoint to resolve stuck meetings (stale active status).

POST /admin/cleanup/stale-meetings — mark meetings stuck in "active" for >90min as completed.
This is an OPERATIONAL tool, not a user-facing endpoint. Use only when meetings are observably stuck.
"""
from fastapi import APIRouter, HTTPException, Header
from typing import Optional

def build_cleanup_router(repo, internal_secret: str) -> APIRouter:
    """Admin-only cleanup router for stale meetings."""
    router = APIRouter()

    @router.post("/admin/cleanup/stale-meetings")
    async def cleanup_stale_meetings(
        x_internal_secret: Optional[str] = Header(default=None),
    ):
        # Verify internal secret
        if not internal_secret or x_internal_secret != internal_secret:
            raise HTTPException(status_code=401, detail="Unauthorized")

        # Mark meetings stuck in "active" for >90 minutes as completed
        count = await repo.update_stale_meetings(
            status_from="active",
            status_to="completed",
            min_age_minutes=90,
            reason="auto_timeout_stale_active"
        )

        return {
            "cleaned_up": count,
            "status": "completed",
            "reason": "auto_timeout_stale_active"
        }

    return router
