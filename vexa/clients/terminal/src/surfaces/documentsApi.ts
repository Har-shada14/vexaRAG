/** Data-access for the Documents surface — thin, typed calls to the /api/knowledge-base
 *  /documents routes (SoC: the surface renders, this module fetches, same convention as
 *  tokensApi.ts/routinesApi.ts). Chat/generation data-access lives in chatApi.ts — this module
 *  is upload + list only, matching what documents.tsx itself now renders. */
import { ApiError, getJson } from "./apiClient";

export type DocumentStatus = "processing" | "ready" | "failed";
export type DocumentSource = "uploaded" | "generated_chat";

export interface KBDocument {
  id: string;
  filename: string;
  file_type: string;
  status: DocumentStatus;
  error_message?: string | null;
  chunk_count?: number | null;
  upload_date: string;
  source: DocumentSource;
}

export async function listDocuments(): Promise<KBDocument[]> {
  return getJson<KBDocument[]>("/api/knowledge-base/documents", { cache: "no-store" });
}

// A duplicate (same content SHA-256 as an already-existing Source) is an expected, normal
// outcome the UI must handle specifically — never a failure to report via presentError. So
// upload deliberately does NOT go through apiClient's fail-loud getJson (which would throw and
// swallow the structured `existing_document` payload the backend's 409 response carries) — it
// uses a raw fetch instead, branching on status 409 itself, and only THROWS the same ApiError
// getJson would for a genuine failure (network error, 422, 500, ...).
export type UploadResult =
  | { kind: "ok"; document: KBDocument }
  | { kind: "duplicate"; existing: KBDocument };

async function _uploadFile(endpoint: string, file: File, opts?: { replaceId?: string }): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", file);
  if (opts?.replaceId) form.append("replace_id", opts.replaceId);

  let r: Response;
  try {
    r = await fetch(endpoint, { method: "POST", body: form });
  } catch (e) {
    throw new ApiError(0, e instanceof Error ? e.message : "network error", endpoint);
  }
  if (r.status === 409) {
    const body = (await r.json().catch(() => ({}))) as { existing_document?: KBDocument };
    if (body.existing_document) return { kind: "duplicate", existing: body.existing_document };
    // A 409 without the expected shape is a real failure, not a recognized duplicate — fall
    // through to the same "throw a real ApiError" path below rather than silently ignoring it.
  }
  if (!r.ok || r.status === 409) {
    let detail = "";
    try {
      const b = (await r.json()) as { detail?: unknown; error?: unknown };
      const d = b?.detail ?? b?.error;
      detail = typeof d === "string" ? d : d != null ? JSON.stringify(d).slice(0, 200) : "";
    } catch {
      /* body wasn't JSON — the status alone is the signal */
    }
    throw new ApiError(r.status, detail, endpoint);
  }
  return { kind: "ok", document: (await r.json()) as KBDocument };
}

export async function uploadDocument(file: File, opts?: { replaceId?: string }): Promise<UploadResult> {
  return _uploadFile("/api/knowledge-base/documents", file, opts);
}

// Audio — a Source like any other, transcribed on the backend (custom-backend/knowledge-base's
// POST /audio, reusing the same transcription engine meeting recordings already go through)
// instead of parsed; same UploadResult shape (including duplicate detection), same list, same
// everything else.
export async function uploadAudio(file: File, opts?: { replaceId?: string }): Promise<UploadResult> {
  return _uploadFile("/api/knowledge-base/audio", file, opts);
}

// Video — a Source like any other, with one added backend step: its audio track is extracted
// (ffmpeg) before being fed through the SAME transcription pipeline audio uploads already use
// (custom-backend/knowledge-base's POST /video). Same UploadResult shape (including duplicate
// detection), same list, same everything else (COR-21).
export async function uploadVideo(file: File, opts?: { replaceId?: string }): Promise<UploadResult> {
  return _uploadFile("/api/knowledge-base/video", file, opts);
}

export async function deleteDocument(id: string): Promise<void> {
  await getJson<{ success: boolean }>(`/api/knowledge-base/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
}
