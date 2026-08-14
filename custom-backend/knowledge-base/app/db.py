"""Database engine/session for knowledge-base's own document registry (status tracking).
Postgres+pgvector, same pattern as notes-generation/app/db.py and projects/app/db.py — own
container/volume, own port. The chunks + embeddings themselves live in a SEPARATE table
managed directly by LlamaIndex's PGVectorStore (see vector_store.py), not through this
SQLAlchemy engine — this one is metadata-only (one row per uploaded document)."""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

DATABASE_URL = os.environ.get(
    "KB_DATABASE_URL",
    "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5461/knowledge_base",
)

# SQLite (tests only — production is always Postgres): a plain engine hands each connection
# its own separate :memory: database, so a table created by one checkout is invisible to the
# next. StaticPool pins the whole engine to ONE connection so the schema survives.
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
