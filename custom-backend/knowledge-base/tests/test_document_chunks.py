"""GET /documents/{id}/chunks — added read-only for knowledge-graph's fact-extraction poll (see
app/main.py's docstring on the route). Verifies it 404s on an unknown document and returns the
concatenated chunk text on a known one, without touching upload/processing at all."""
import os

os.environ["KB_DATABASE_URL"] = "sqlite:///:memory:"

from fastapi.testclient import TestClient  # noqa: E402

from app import main, vector_store  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Document  # noqa: E402

Base.metadata.create_all(bind=engine)

client = TestClient(main.app)


def test_document_chunks_404_for_unknown_document():
    r = client.get("/documents/does-not-exist/chunks")
    assert r.status_code == 404


def test_document_chunks_returns_concatenated_text(monkeypatch):
    db = SessionLocal()
    try:
        db.add(Document(id="doc1", filename="charter.pdf", file_type="pdf", status="ready"))
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(vector_store, "document_chunks_text", lambda doc_id: "page 1 text\n\npage 2 text")

    r = client.get("/documents/doc1/chunks")
    assert r.status_code == 200
    assert r.json() == {"document_id": "doc1", "text": "page 1 text\n\npage 2 text"}


def test_document_chunks_empty_when_nothing_indexed_yet(monkeypatch):
    db = SessionLocal()
    try:
        db.add(Document(id="doc2", filename="still-processing.pdf", file_type="pdf", status="processing"))
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(vector_store, "document_chunks_text", lambda doc_id: None)

    r = client.get("/documents/doc2/chunks")
    assert r.status_code == 200
    assert r.json() == {"document_id": "doc2", "text": ""}
