"""Database engine/session for the projects service.

Postgres, per the driver already earmarked in requirements.txt. Local dev DB is started via
docker-compose.yml in this folder (its own container, own port — see README.md).
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.environ.get(
    "PROJECTS_DATABASE_URL",
    "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5459/projects",
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
