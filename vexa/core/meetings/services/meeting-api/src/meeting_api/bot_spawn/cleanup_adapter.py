"""Database adapter for cleaning up stale meetings."""
from datetime import datetime, timedelta, timezone
from typing import Optional

async def cleanup_stale_meetings(
    session,
    status_from: str = "active",
    status_to: str = "completed",
    min_age_minutes: int = 90,
    reason: str = "auto_timeout_stale_active"
) -> int:
    """Mark meetings stuck in `status_from` for >min_age_minutes as `status_to`.

    Returns the count of rows updated.
    """
    from sqlalchemy import update, and_
    from ..sessions.models import Meeting

    cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=min_age_minutes)

    stmt = (
        update(Meeting)
        .where(
            and_(
                Meeting.status == status_from,
                Meeting.created_at < cutoff_time,
            )
        )
        .values(
            status=status_to,
            updated_at=datetime.now(timezone.utc),
            data={"completion_reason": reason}  # Update data field
        )
    )

    async with session() as db:
        result = await db.execute(stmt)
        await db.commit()
        return result.rowcount
