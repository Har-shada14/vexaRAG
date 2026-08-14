"""Database engine/session for email-sender. Postgres, same pattern as projects/notes-generation
— own container/volume, own port (see docker-compose.yml)."""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

DATABASE_URL = os.environ.get(
    "EMAIL_DATABASE_URL",
    # Port 5464, not 5461 — 5461 is knowledge-base's DB (pre-existing conflict, see docker-compose.yml).
    "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5464/email",
)

# SQLite (tests only — production is always Postgres): StaticPool pins the engine to ONE
# connection so a :memory: schema survives across checkouts (see notes-generation/app/db.py).
_is_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=not _is_sqlite,
    **({"connect_args": {"check_same_thread": False}, "poolclass": StaticPool} if _is_sqlite else {}),
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
