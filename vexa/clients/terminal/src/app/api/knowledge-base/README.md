# api/knowledge-base (document upload + RAG chat + document generation)

Server-side proxy to the custom-backend `knowledge-base` service (`KNOWLEDGE_BASE_SERVICE_URL`,
default `http://127.0.0.1:9107`). `currentUser.ts` mirrors `api/notes/currentUser.ts` — identity
resolved from the validated `vexa-token` auth cookie; knowledge-base itself has no per-user
scoping yet, gating is for consistency with every other custom-backend proxy in this app.

- `documents/route.ts` — `GET` lists uploaded documents with status; `POST` forwards a
  multipart upload as-is.
- `chat/route.ts` — `POST {question, document_id?}`. The knowledge-base service itself detects
  a "generate a document" intent in `question` and returns `generated_document` inline when it
  fires; this route is a plain passthrough.
- `files/[filename]/route.ts` — `GET`, streams a generated document back for download.
