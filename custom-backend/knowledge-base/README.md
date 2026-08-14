# knowledge-base

Vector-indexed retrieval (pgvector + LlamaIndex) over meeting transcripts, generated
notes, and chat-connector messages, backing both a chat-with-your-knowledge feature
and document generation (notes-generation can query this for prior context, the
same way Vexa's own copilot reads its `kg/` workspace files today).

**Why not reuse Vexa's `kg/` file-based workspace?** That's a markdown-files-in-git
model, read via grep/file-tree APIs — fine for a human browsing files, but not a
similarity-search substrate. This product needs semantic retrieval (embeddings +
vector search) scoped per project, which pgvector + LlamaIndex give directly.

## Status

Scaffold only. `GET /health` works. No DB, no embeddings, no indexing yet.

## Run

Requires Postgres with the `pgvector` extension enabled (own database — not Vexa's).

```bash
cd custom-backend/knowledge-base
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9107
```

## Next (build one at a time)

1. Postgres + pgvector schema (documents, chunks, embeddings), scoped by
   `project_id` (calls `projects` for authorization).
2. `POST /ingest` — chunk + embed a document (transcript, generated note, chat
   message) and store it.
3. `POST /query` — similarity search, returning ranked chunks with source
   references, for notes-generation and any chat UI to consume.
