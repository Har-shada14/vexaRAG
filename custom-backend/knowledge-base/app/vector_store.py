"""LlamaIndex wiring: pgvector-backed storage + Ollama embeddings + text splitting. ONE shared
PGVectorStore table ("kb_chunks") holds chunks from BOTH sources — uploaded documents AND
meeting notes — tagged by `source_type` ("document" | "meeting") so retrieval can filter to
either or both. This is the same table the original document-only version used; meeting notes
were added alongside it, not into a separate store, per the brief ("feed both into the SAME
pgvector store")."""
import os
from typing import Optional
from urllib.parse import urlparse

from llama_index.core import Settings, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document as LIDocument
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.vector_stores.postgres import PGVectorStore

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
# Embedding model is SEPARATE from the chat model (ollama_client.OLLAMA_MODEL) and
# configurable on its own — nomic-embed-text is not a chat model, and vice versa.
OLLAMA_EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_EMBED_DIM = int(os.environ.get("OLLAMA_EMBED_DIM", "768"))  # nomic-embed-text's native dim

KB_DATABASE_URL = os.environ.get(
    "KB_DATABASE_URL",
    "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5461/knowledge_base",
)

_embed_model = OllamaEmbedding(model_name=OLLAMA_EMBED_MODEL, base_url=OLLAMA_URL)
Settings.embed_model = _embed_model

_splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)


def _db_params() -> dict:
    """PGVectorStore.from_params wants discrete host/port/db/user/password, not a URL."""
    u = urlparse(KB_DATABASE_URL.replace("postgresql+psycopg://", "postgresql://"))
    return {
        "host": u.hostname, "port": str(u.port or 5432),
        "database": u.path.lstrip("/"), "user": u.username, "password": u.password,
    }


def _vector_store() -> PGVectorStore:
    p = _db_params()
    return PGVectorStore.from_params(
        host=p["host"], port=p["port"], database=p["database"],
        user=p["user"], password=p["password"],
        table_name="kb_chunks", embed_dim=OLLAMA_EMBED_DIM,
        use_jsonb=True,  # required for metadata filtering (scope) to work
    )


def build_chunks_source(sections, *, source_type: str, date: str, meeting_id: Optional[str] = None,
                         document_id: Optional[str] = None, filename: Optional[str] = None,
                         file_type: Optional[str] = None, title: Optional[str] = None,
                         platform: Optional[str] = None) -> list:
    """One LlamaIndex Document per (location, text) section — SentenceSplitter copies parent
    metadata onto every derived chunk automatically, so citations can carry a location.

    Metadata keys are prefixed `kb_` for the id fields (`kb_document_id`, `kb_meeting_id`), NOT
    bare `document_id`/`meeting_id` — llama_index.core.vector_stores.utils.node_to_metadata_dict
    unconditionally overwrites a bare `document_id` key with its own internal ref_doc_id ("for
    Chroma" backward-compat), silently clobbering it before it reaches Postgres (confirmed by
    reading the installed package source after document-scoped retrieval returned zero results
    in testing). `meeting_id` isn't independently confirmed reserved, but it's kept `kb_`-prefixed
    too for the same-shape consistency the filter-building code below relies on."""
    docs = []
    for location, text in sections:
        docs.append(LIDocument(
            text=text,
            metadata={
                "source_type": source_type,
                "kb_document_id": document_id,
                "kb_meeting_id": meeting_id,
                "filename": filename,
                "file_type": file_type,
                "title": title,
                "platform": platform,
                "date": date,
                "location": location,
            },
        ))
    return docs


def index_documents(li_documents: list) -> int:
    """Chunk + embed + store. Returns the number of chunks written."""
    vector_store = _vector_store()
    storage_context = StorageContext.from_defaults(vector_store=vector_store)
    nodes = _splitter.get_nodes_from_documents(li_documents)
    VectorStoreIndex(nodes, storage_context=storage_context, embed_model=_embed_model)
    return len(nodes)


def _scope_filters(*, meeting_ids: Optional[list[str]], document_ids: Optional[list[str]]) -> Optional[MetadataFilters]:
    parts = []
    if meeting_ids:
        parts.append(MetadataFilter(key="kb_meeting_id", value=meeting_ids, operator=FilterOperator.IN))
    if document_ids:
        parts.append(MetadataFilter(key="kb_document_id", value=document_ids, operator=FilterOperator.IN))
    if not parts:
        return None
    if len(parts) == 1:
        return MetadataFilters(filters=parts)
    return MetadataFilters(filters=parts, condition=FilterCondition.OR)


def retrieve(question: str, *, meeting_ids: Optional[list[str]] = None,
             document_ids: Optional[list[str]] = None, top_k: int = 5):
    """Similarity search over every indexed chunk, or just the given meeting(s)/document(s)."""
    vector_store = _vector_store()
    index = VectorStoreIndex.from_vector_store(vector_store, embed_model=_embed_model)
    filters = _scope_filters(meeting_ids=meeting_ids, document_ids=document_ids)
    retriever = index.as_retriever(similarity_top_k=top_k, filters=filters)
    return retriever.retrieve(question)


def known_meetings() -> list[dict]:
    """Distinct {id, title, date, platform, snippet} for every meeting already indexed — the
    candidate pool scope resolution AND free-text disambiguation match questions against.
    `snippet` (the summary chunk's own text) exists because a meeting's title is often just
    "{platform} · {native_id}" with no human-distinguishing words at all — disambiguation by
    content ("the one about task codes") needs more than the title to work (caught in testing:
    two same-day meetings with opaque titles were indistinguishable by title text alone)."""
    return _distinct_sources("meeting")


def known_documents() -> list[dict]:
    """Distinct {id, filename, date, snippet} for every document already indexed."""
    return _distinct_sources("document")


def delete_document_chunks(document_id: str) -> int:
    """Removes every chunk belonging to one document from the vector store — the retrieval-side
    half of deleting a document (the caller, main.py's DELETE /documents/{id}, separately removes
    the `documents` row itself). Same raw-psycopg connection pattern as _distinct_sources, since
    PGVectorStore's own API has no delete-by-arbitrary-metadata operation — only delete-by-node-id
    or delete-by-ref-doc-id, neither of which matches how this store keys a document (kb_document_id
    in metadata_, not LlamaIndex's own ref_doc_id). Returns the number of chunk rows deleted, so
    the caller can tell "deleted N chunks" from "found nothing to delete" (e.g. a document whose
    background processing failed before any chunk was ever written)."""
    import psycopg

    p = _db_params()
    conn_str = f"host={p['host']} port={p['port']} dbname={p['database']} user={p['user']} password={p['password']}"
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM data_kb_chunks WHERE metadata_->>'kb_document_id' = %s", (document_id,))
            deleted = cur.rowcount
        conn.commit()
    return deleted


def document_chunks_text(document_id: str) -> Optional[str]:
    """Every indexed chunk for one document, concatenated in original (insertion) order — the
    raw uploaded file itself is deleted once processing finishes (main.py's `_process_document`),
    so this IS the only place a document's full text still lives. Read-only; added for
    knowledge-graph's fact-extraction poll (`GET /documents/{id}/chunks`) — does not touch upload
    or `_process_document` at all. None if the document has no chunks yet (still processing,
    failed, or an unknown id — the caller's own `documents` row lookup handles "unknown id" with
    a proper 404; this just reports "nothing indexed" either way)."""
    import psycopg

    p = _db_params()
    conn_str = f"host={p['host']} port={p['port']} dbname={p['database']} user={p['user']} password={p['password']}"
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT text FROM data_kb_chunks WHERE metadata_->>'kb_document_id' = %s ORDER BY id",
                (document_id,),
            )
            rows = cur.fetchall()
    if not rows:
        return None
    return "\n\n".join(r[0] for r in rows if r[0])


def _distinct_sources(source_type: str) -> list[dict]:
    import psycopg

    p = _db_params()
    conn_str = f"host={p['host']} port={p['port']} dbname={p['database']} user={p['user']} password={p['password']}"
    id_key = "kb_meeting_id" if source_type == "meeting" else "kb_document_id"
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""SELECT DISTINCT ON (metadata_->>'{id_key}')
                        metadata_->>'{id_key}', metadata_->>'title', metadata_->>'filename',
                        metadata_->>'date', metadata_->>'platform', text
                    FROM data_kb_chunks
                    WHERE metadata_->>'source_type' = %s
                    ORDER BY metadata_->>'{id_key}', (metadata_->>'location' = 'summary') DESC""",
                (source_type,),
            )
            rows = cur.fetchall()
    return [
        {"id": r[0], "title": r[1], "filename": r[2], "date": r[3], "platform": r[4], "snippet": r[5]}
        for r in rows if r[0]
    ]
