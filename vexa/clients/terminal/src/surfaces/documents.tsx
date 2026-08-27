"use client";
/** Sources — upload PDF/DOCX/PPTX/XLSX/TXT and see status (processing/ready/failed), via a
 *  unified "+ Add Source" menu. Backed by the custom-backend `knowledge-base` service through
 *  /api/knowledge-base/*. Nested INSIDE "Knowledge" — its left-rail nav entry (`SourcesNav`,
 *  exported below) is rendered by workspace.tsx's own Knowledge panel, not registered as its own
 *  top-level `registerList` item anymore. The center-panel tab itself (`registerTab("documents",
 *  ...)`) is unchanged — only where the CLICKABLE ENTRY POINT lives moved, per the brief's
 *  "Sources inside Knowledge, not its own top-level section." Internal id/kind strings stay
 *  "documents" (the registry key other code may look up) — only the user-visible label/copy is
 *  "Sources".
 *
 *  Chat (asking questions and generating documents from uploaded content AND meeting notes)
 *  lives in the separate "Chat" surface (knowledgeChat.tsx) — this tab is upload + list ONLY, per
 *  the brief's own boundary: chat here would duplicate the unified Chat section, which searches
 *  across both documents and meetings and handles scope disambiguation this tab has no room for.
 *
 *  "+ Add Source" menu: "Upload Document", "Upload Audio", and "Upload Video" (COR-21) are real
 *  — each its own file input/validation/documentsApi call, triggered from a menu item instead of
 *  a standalone dropzone. Image/git/database/web-search remain deliberately disabled, "Coming
 *  soon"-labeled placeholders — no fake upload flow, no backend for them; this is UI-only
 *  groundwork so the menu is honest about what's actually implemented versus planned.
 */
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { type TabDescriptor } from "../workbench/layout";
import { registerTab } from "../contributions";
import { Icon } from "../ui-kit";
import { Modal } from "../ui-kit/Modal";
import { usePreviewPinTab } from "./previewPinTab";
import { presentError } from "./apiClient";
import { deleteDocument, listDocuments, uploadAudio, uploadDocument, uploadVideo, type KBDocument, type UploadResult } from "./documentsApi";

export const SOURCES_BOARD: TabDescriptor = { id: "board:documents", title: "Sources", kind: "documents", params: {}, context: null };

const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.txt";
const ALLOWED_EXT = new Set(["pdf", "docx", "pptx", "xlsx", "txt"]);

// Audio — a Source like any other document type, just transcribed (WhisperX/faster-whisper, the
// same engine meeting recordings already go through) instead of parsed, on the backend
// (custom-backend/knowledge-base's new POST /audio). mp3/wav/m4a are what's actually
// advertised/tested; the transcription worker itself has no real format allow-list (it falls
// back to ffmpeg for anything soundfile can't decode directly), but these three are what this
// UI offers.
const AUDIO_ACCEPT = ".mp3,.wav,.m4a";
const ALLOWED_AUDIO_EXT = new Set(["mp3", "wav", "m4a"]);

// Video (COR-21) — a Source like any other, reusing the exact same transcription pipeline audio
// already goes through, with one added backend step: its audio track is extracted (ffmpeg) first
// (custom-backend/knowledge-base's POST /video). mp4/mov are what's advertised/tested; mp4 is
// the safe bet for inline browser playback, mov's is codec-dependent (see documents.tsx's
// DocumentRow comment on preview).
const VIDEO_ACCEPT = ".mp4,.mov";
const ALLOWED_VIDEO_EXT = new Set(["mp4", "mov"]);

function extOf(filename: string): string {
  const i = filename.lastIndexOf(".");
  return i === -1 ? "" : filename.slice(i + 1).toLowerCase();
}

// ── nav entry point — rendered inside Knowledge's own panel (workspace.tsx), not a top-level
//    rail item of its own. Exported for that reuse. ──────────────────────────────────────────
export function SourcesNav() {
  const nav = usePreviewPinTab<HTMLButtonElement>(SOURCES_BOARD);
  return (
    <button onClick={nav.onClick} onDoubleClick={nav.onDoubleClick} style={{ display: "flex", alignItems: "center", gap: 8, width: "100%", padding: "8px 9px", borderRadius: 7, border: "1px solid var(--line2)", background: "var(--panel)", color: "var(--t1)", fontSize: 13, cursor: "pointer" }}>
      <Icon name="file" size={14} />Sources
    </button>
  );
}

// ── status pill ─────────────────────────────────────────────────────────────────────
const STATUS_COLOR: Record<string, string> = { processing: "var(--t3)", ready: "var(--green)", failed: "var(--danger)" };

function StatusPill({ status }: { status: string }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 11, fontWeight: 600, color: STATUS_COLOR[status] ?? "var(--t3)" }}>
      <span style={{ width: 6, height: 6, borderRadius: "50%", background: STATUS_COLOR[status] ?? "var(--t3)" }} />
      {status}
    </span>
  );
}

// ── "+ Add Source" menu ──────────────────────────────────────────────────────────────
// Deliberately a small, self-contained menu (not the shared ui-kit ContextMenu) — that component
// has no notion of a disabled item today, is used by several unrelated surfaces, and this task's
// own boundary is "Sources/Documents-related files only." Building it here keeps the disabled +
// "Coming soon" behavior fully local to this file.
interface SourceMenuItem {
  id: string;
  label: string;
  icon: string;
  available: boolean;
}

const SOURCE_MENU_ITEMS: SourceMenuItem[] = [
  { id: "document", label: "Upload Document", icon: "file", available: true },
  { id: "video", label: "Upload Video", icon: "video", available: true },
  { id: "audio", label: "Upload Audio", icon: "mic", available: true },
  { id: "image", label: "Upload Image", icon: "file", available: false },
  { id: "git", label: "Connect Git Repo", icon: "git", available: false },
  { id: "database", label: "Connect Database", icon: "folder", available: false },
  { id: "web", label: "Enable Web Search", icon: "web", available: false },
];

function AddSourceMenu({ onClose, onUploadDocument, onUploadAudio, onUploadVideo }: { onClose: () => void; onUploadDocument: () => void; onUploadAudio: () => void; onUploadVideo: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <>
      {/* Invisible backdrop — closes the menu on an outside click, same convention as ui-kit's Modal. */}
      <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 40 }} />
      <div role="menu" style={{
        position: "absolute", top: "calc(100% + 6px)", left: 0, zIndex: 41, minWidth: 230,
        background: "var(--panel)", border: "1px solid var(--line2)", borderRadius: 9,
        boxShadow: "0 10px 28px rgba(0,0,0,.35)", padding: 4, display: "flex", flexDirection: "column", gap: 1,
      }}>
        {SOURCE_MENU_ITEMS.map((item) => (
          <button
            key={item.id}
            role="menuitem"
            disabled={!item.available}
            title={item.available ? undefined : "Coming soon"}
            onClick={() => {
              if (!item.available) return;
              onClose();
              if (item.id === "document") onUploadDocument();
              if (item.id === "audio") onUploadAudio();
              if (item.id === "video") onUploadVideo();
            }}
            style={{
              display: "flex", alignItems: "center", gap: 9, width: "100%", textAlign: "left",
              padding: "7px 9px", borderRadius: 6, border: "none", background: "transparent",
              color: item.available ? "var(--t1)" : "var(--t3)", fontSize: 12.5,
              cursor: item.available ? "pointer" : "default", opacity: item.available ? 1 : 0.55,
            }}
          >
            <Icon name={item.icon} size={14} style={{ flex: "none", color: item.available ? "var(--t2)" : "var(--t3)" }} />
            <span style={{ flex: 1 }}>{item.label}</span>
            {!item.available && (
              <span style={{
                flex: "none", fontSize: 9.5, fontWeight: 600, color: "var(--t3)", letterSpacing: ".04em",
                textTransform: "uppercase", border: "1px solid var(--line)", borderRadius: 5, padding: "0 5px",
              }}>
                Coming soon
              </span>
            )}
          </button>
        ))}
      </div>
    </>
  );
}

function AddSourceButton({ busy, onUploadDocument, onUploadAudio, onUploadVideo }: { busy: boolean; onUploadDocument: () => void; onUploadAudio: () => void; onUploadVideo: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ position: "relative", display: "inline-flex", alignItems: "center", gap: 8 }}>
      <button onClick={() => setOpen((v) => !v)} disabled={busy} aria-haspopup="menu" aria-expanded={open}
        style={{
          display: "flex", alignItems: "center", gap: 6, padding: "7px 12px", borderRadius: 7, border: "none",
          background: "var(--accent)", color: "var(--on-accent)", fontSize: 12.5, fontWeight: 600,
          cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
        }}>
        <Icon name="plus" size={13} />Add Source
      </button>
      {busy && <span style={{ fontSize: 12, color: "var(--t3)" }}>Uploading…</span>}
      {open && !busy && <AddSourceMenu onClose={() => setOpen(false)} onUploadDocument={onUploadDocument} onUploadAudio={onUploadAudio} onUploadVideo={onUploadVideo} />}
    </div>
  );
}

// ── source list ──────────────────────────────────────────────────────────────────────
// Small outlined tag pill (same shape as meeting.tsx's "shared" badge) — the ONLY visual
// difference between a generated-from-chat Source and an uploaded one; same row, same status
// pipeline, same delete behavior otherwise.
function SourceBadge({ source }: { source: KBDocument["source"] }) {
  const generated = source === "generated_chat";
  return (
    <span title={generated ? "Saved automatically when Chat generated this document" : "Manually uploaded"}
      style={{ flex: "none", fontSize: 9.5, color: generated ? "var(--accent)" : "var(--t3)", border: `1px solid ${generated ? "var(--accent)" : "var(--line)"}`, borderRadius: 5, padding: "0 5px" }}>
      {generated ? "Generated from chat" : "Uploaded"}
    </span>
  );
}

// Opening a document (either kind — uploaded or generated_chat, both persisted the same way in
// UPLOAD_DIR since the storage fix) opens a GENUINE NEW BROWSER TAB via a plain
// `<a target="_blank">` — the same convention used elsewhere in this app for external opens
// (meetingPrep.tsx's meeting_url, workspace.tsx's repo_url, workspaceManage.tsx's GitHub link).
// Deliberately NOT an in-app tab/iframe (an earlier version of this fix embedded one; that's been
// removed per correction — this app's own UI stays out of it entirely). The backend's
// `GET /documents/{id}/preview` still sets `Content-Disposition: inline` (unchanged from that
// same earlier fix), so the browser's OWN new tab renders the file natively instead of
// downloading it — PDF via the browser's built-in viewer, DOCX via the mammoth-converted HTML
// main.py's `preview_document` already returns. A document processed before the storage fix has
// no surviving file and 404s in the new tab; that's expected, not a bug — re-uploading it fixes
// that retroactively.
function DocumentRow({ doc, onDeleteClick }: { doc: KBDocument; onDeleteClick: (doc: KBDocument) => void }) {
  const isAudio = ALLOWED_AUDIO_EXT.has(doc.file_type);
  const isVideo = ALLOWED_VIDEO_EXT.has(doc.file_type);
  const [deleteHover, setDeleteHover] = useState(false);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "9px 11px", borderRadius: 8, fontSize: 13, border: "1px solid var(--line)", background: "var(--panel)" }}>
      <span title={isAudio ? "Audio" : isVideo ? "Video" : undefined} style={{ display: "flex", flex: "none" }}>
        <Icon name={isAudio ? "mic" : isVideo ? "video" : "file"} size={14} style={{ color: "var(--t3)" }} />
      </span>
      <a
        href={`/api/knowledge-base/documents/${encodeURIComponent(doc.id)}/preview`}
        target="_blank"
        rel="noreferrer"
        title={doc.filename}
        style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: "var(--t1)", textDecoration: "none" }}
      >
        {doc.filename}
      </a>
      {doc.status === "failed" && doc.error_message && (
        <span title={doc.error_message} style={{ color: "var(--t3)", cursor: "help" }}><Icon name="info" size={13} /></span>
      )}
      <SourceBadge source={doc.source} />
      <StatusPill status={doc.status} />
      <button
        onClick={(e) => { e.stopPropagation(); onDeleteClick(doc); }}
        onMouseEnter={() => setDeleteHover(true)}
        onMouseLeave={() => setDeleteHover(false)}
        title="Delete this source"
        style={{ background: "none", border: "none", color: deleteHover ? "var(--danger)" : "var(--t3)", cursor: "pointer", padding: 3, display: "flex", flex: "none" }}>
        <Icon name="trash" size={13} />
      </button>
    </div>
  );
}

// ── duplicate-upload prompt ──────────────────────────────────────────────────────────
// Shown when the backend's content-hash check (custom-backend/knowledge-base's
// _check_duplicate_or_replace) finds a byte-identical existing Source. Never silent — the user
// explicitly picks "Replace" (delete the old one, including its embeddings/facts, and process
// this upload in its place) or "Keep existing" (discard this upload attempt entirely, no
// backend call at all).
interface PendingDuplicate {
  file: File;
  isAudio: boolean;
  isVideo: boolean;
  existing: KBDocument;
}

function DuplicatePrompt({ pending, onReplace, onKeep, busy }: { pending: PendingDuplicate; onReplace: () => void; onKeep: () => void; busy: boolean }) {
  return (
    <div role="alertdialog" style={{
      marginTop: 10, padding: "12px 14px", borderRadius: 9, border: "1px solid var(--warn)",
      background: "var(--warnbg)", display: "flex", flexDirection: "column", gap: 10,
    }}>
      <div style={{ fontSize: 12.5, color: "var(--t1)" }}>
        {"This file already exists in your Sources as "}
        <b>{`“${pending.existing.filename}”`}</b>
        {" — do you want to replace it, or keep the existing one?"}
      </div>
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={onReplace} disabled={busy} style={{
          fontSize: 12, fontWeight: 600, padding: "6px 12px", borderRadius: 6, border: "1px solid var(--accent)",
          background: "var(--accent)", color: "var(--on-accent)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
        }}>
          Replace
        </button>
        <button onClick={onKeep} disabled={busy} style={{
          fontSize: 12, padding: "6px 12px", borderRadius: 6, border: "1px solid var(--line2)",
          background: "var(--panel)", color: "var(--t1)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
        }}>
          Keep existing
        </button>
      </div>
    </div>
  );
}

// ── delete confirmation ───────────────────────────────────────────────────────────────
// Gates the ALREADY-WORKING delete call (documentsApi.deleteDocument → DELETE /documents/{id},
// which removes the file + embeddings + facts) behind an explicit confirm step — no change to
// that underlying logic at all, only when it fires. Same dialog, same behavior, for both an
// uploaded and a generated_chat Source (DocumentRow doesn't branch on `doc.source` here — nothing
// about this depends on how the Source was created). Reuses ui-kit's shared Modal, so "Cancel",
// clicking outside, and Escape all close it with zero further action — Modal already handles all
// three; only "Delete" itself calls onConfirm.
// Redesign v3 — a calmer, more deliberately "branded" take after feedback that the bouncy
// overshoot + infinite pulse ring read as busy rather than professional. This version leans on
// the iSource accent color as actual CHROME (a top accent bar bleeding to the card edges, an
// accent-filled icon chip) instead of a decorative ring, and uses one unified, non-bouncy
// entrance (fade + gentle scale, no rotation, no looping animation) — a single confident motion
// rather than five separately-timed pieces. Still plain CSS (@keyframes need a real stylesheet
// rule), still scoped under one unique class prefix (kbdc-) local to this component only — no
// shared files touched, stays inside the Sources-only file boundary.
const DELETE_DIALOG_ANIM_CSS = `
@keyframes kbdc-bar-in { 0% { transform: scaleX(0); } 100% { transform: scaleX(1); } }
@keyframes kbdc-rise-in { 0% { opacity: 0; transform: translateY(10px) scale(.97); } 100% { opacity: 1; transform: translateY(0) scale(1); } }
.kbdc-bar { animation: kbdc-bar-in .45s cubic-bezier(.16,1,.3,1) .05s both; transform-origin: left center; }
.kbdc-body { animation: kbdc-rise-in .38s cubic-bezier(.16,1,.3,1) .1s both; }
.kbdc-btn { transition: transform .12s ease, box-shadow .12s ease, border-color .15s ease, background .15s ease, filter .15s ease; }
.kbdc-btn:hover:not(:disabled) { transform: translateY(-1px); }
.kbdc-btn:active:not(:disabled) { transform: translateY(0); filter: brightness(.95); }
.kbdc-cancel:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.kbdc-delete:hover:not(:disabled) { box-shadow: 0 4px 12px rgba(0,0,0,.3); }
@media (prefers-reduced-motion: reduce) {
  .kbdc-bar, .kbdc-body { animation: none; }
  .kbdc-btn, .kbdc-btn:hover, .kbdc-btn:active { transform: none; }
}
`;

function DeleteConfirmDialog({ filename, onConfirm, onCancel, busy }: { filename: string; onConfirm: () => void; onCancel: () => void; busy: boolean }) {
  return (
    <Modal title="Delete source" onClose={onCancel} width={280}>
      <style>{DELETE_DIALOG_ANIM_CSS}</style>
      {/* Accent bar bleeds to the card's own edges (negative margin cancels Modal's 18px padding)
          — the iSource accent color as a real piece of chrome, not just a text/border accent,
          and the one visual flourish this design leans on: it wipes in left-to-right on open. */}
      <div className="kbdc-bar" style={{ margin: "-18px -18px 14px", height: 4, background: "var(--accent)", borderRadius: "12px 12px 0 0" }} />
      <div className="kbdc-body" style={{ display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", padding: "0 0 14px" }}>
        {/* Rounded-square icon chip filled solid in the accent color (not a red ring) — the
            destructive-warning role is still carried by the trash glyph + the red Delete button
            below; this chip's job is purely brand presence, sized to a compact card. */}
        <div style={{
          width: 38, height: 38, borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center",
          background: "var(--accent)", marginBottom: 10, boxShadow: "0 3px 10px rgba(0,0,0,.2)",
        }}>
          <Icon name="trash" size={16} style={{ color: "var(--on-accent)" }} />
        </div>
        <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--t1)", marginBottom: 3 }}>
          Are you sure you want to delete
        </div>
        <div style={{ fontSize: 12.5, fontWeight: 700, color: "var(--accent)", wordBreak: "break-word", maxWidth: 220, lineHeight: 1.35 }}>
          {`"${filename}"`}
        </div>
      </div>
      <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
        <button onClick={onCancel} disabled={busy} className="kbdc-btn kbdc-cancel" style={{
          fontSize: 12, fontWeight: 600, padding: "6px 16px", borderRadius: 7, border: "1px solid var(--line2)",
          background: "var(--panel)", color: "var(--t1)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
        }}>
          Cancel
        </button>
        <button onClick={onConfirm} disabled={busy} className="kbdc-btn kbdc-delete" style={{
          fontSize: 12, fontWeight: 700, padding: "6px 16px", borderRadius: 7, border: "1px solid var(--danger)",
          background: "var(--danger)", color: "#fff", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
          boxShadow: "0 2px 8px rgba(0,0,0,.25)",
        }}>
          {busy ? "Deleting…" : "Delete"}
        </button>
      </div>
    </Modal>
  );
}

// ── main center panel (kind "documents") ─────────────────────────────────────────────
function SourcesPanel() {
  const [docs, setDocs] = useState<KBDocument[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [pendingDuplicate, setPendingDuplicate] = useState<PendingDuplicate | null>(null);
  const [pendingDelete, setPendingDelete] = useState<KBDocument | null>(null);
  const [deleting, setDeleting] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const audioInputRef = useRef<HTMLInputElement>(null);
  const videoInputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      const rows = await listDocuments();
      setDocs(rows);
      setLoadError(null);
    } catch (e: unknown) {
      setLoadError(presentError(e).headline);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  // Poll while anything is still processing — the whole point of an async status endpoint is
  // seeing "processing" flip to "ready"/"failed" without a manual refresh.
  useEffect(() => {
    if (!docs.some((d) => d.status === "processing")) return;
    const t = setInterval(() => { void refresh(); }, 2500);
    return () => clearInterval(t);
  }, [docs, refresh]);

  // Shared by every trigger path — the "+ Add Source" → "Upload Document"/"Upload Audio" file
  // pickers AND the drop zone below (which accepts either kind, same as either menu item would).
  // Same busy-state handling regardless of kind; only which extension set matched, and which
  // documentsApi call that implies, differs. A "duplicate" result (same content-hash as an
  // existing Source) never reaches refresh() — it opens the replace/keep-existing prompt instead
  // of silently processing a byte-identical re-upload.
  const accept = useCallback((file: File | undefined) => {
    if (!file) return;
    const ext = extOf(file.name);
    const isAudio = ALLOWED_AUDIO_EXT.has(ext);
    const isVideo = ALLOWED_VIDEO_EXT.has(ext);
    if (!ALLOWED_EXT.has(ext) && !isAudio && !isVideo) {
      setLoadError(`Unsupported file type — supported types are PDF, DOCX, PPTX, XLSX, TXT, MP3, WAV, M4A, MP4, MOV.`);
      return;
    }
    setLoadError(null);
    void (async () => {
      setUploading(true);
      try {
        const result = await (isAudio ? uploadAudio(file) : isVideo ? uploadVideo(file) : uploadDocument(file));
        if (result.kind === "duplicate") {
          setPendingDuplicate({ file, isAudio, isVideo, existing: result.existing });
          return;
        }
        await refresh();
      } catch (e: unknown) {
        setLoadError(presentError(e).headline);
      } finally {
        setUploading(false);
      }
    })();
  }, [refresh]);

  // "Replace": re-submits the SAME file with replace_id set — the backend deletes the old
  // document (file + embeddings + row; its facts follow via knowledge-graph's own existing
  // orphaned-fact prune, since that already reacts to any document disappearing from Sources)
  // and processes this upload in its place, skipping the duplicate check entirely (the user just
  // confirmed intent — replace_id always short-circuits _check_duplicate_or_replace server-side,
  // so a "duplicate" result here genuinely can't happen; surfaced as a plain error, not silently
  // ignored, if the backend's contract were ever violated). "Keep existing": pure client-side
  // no-op, no backend call at all — exactly "discard the new upload attempt entirely, do nothing."
  const onReplaceDuplicate = useCallback(() => {
    if (!pendingDuplicate) return;
    const { file, isAudio, isVideo, existing } = pendingDuplicate;
    setPendingDuplicate(null);
    void (async () => {
      setUploading(true);
      try {
        const result: UploadResult = await (isAudio ? uploadAudio(file, { replaceId: existing.id }) : isVideo ? uploadVideo(file, { replaceId: existing.id }) : uploadDocument(file, { replaceId: existing.id }));
        if (result.kind === "ok") {
          await refresh();
        } else {
          setLoadError("Replace didn't complete as expected — please try again.");
        }
      } catch (e: unknown) {
        setLoadError(presentError(e).headline);
      } finally {
        setUploading(false);
      }
    })();
  }, [pendingDuplicate, refresh]);

  const onKeepExisting = useCallback(() => {
    setPendingDuplicate(null);
  }, []);

  // ── drag-and-drop onto the "+ Add Source" area — same accept() above, so same validation and
  // same upload flow as the click-to-browse path. A counter (not a plain boolean) survives
  // dragenter/dragleave firing on child elements as the pointer crosses the header/description. ──
  const [dragOver, setDragOver] = useState(false);
  const dragCounterRef = useRef(0);

  const onDropZoneDragEnter = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (uploading) return;
    dragCounterRef.current += 1;
    setDragOver(true);
  }, [uploading]);

  const onDropZoneDragOver = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = uploading ? "none" : "copy";
  }, [uploading]);

  const onDropZoneDragLeave = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    dragCounterRef.current = Math.max(0, dragCounterRef.current - 1);
    if (dragCounterRef.current === 0) setDragOver(false);
  }, []);

  const onDropZoneDrop = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    dragCounterRef.current = 0;
    setDragOver(false);
    if (uploading) return;
    accept(e.dataTransfer.files?.[0]);
  }, [uploading, accept]);

  // Opens the confirm dialog — no backend call yet. Identical for an uploaded or generated_chat
  // Source; DocumentRow hands back the doc regardless of `doc.source`.
  const onDeleteClick = useCallback((doc: KBDocument) => {
    setPendingDelete(doc);
  }, []);

  const onCancelDelete = useCallback(() => {
    setPendingDelete(null);
  }, []);

  // The ONLY place DELETE /documents/{id} is actually called — exactly the same call and the
  // same post-success list update as before this confirm step existed.
  const onConfirmDelete = useCallback(() => {
    if (!pendingDelete) return;
    const { id } = pendingDelete;
    void (async () => {
      setDeleting(true);
      try {
        await deleteDocument(id);
        setDocs((prev) => prev.filter((d) => d.id !== id));
        setPendingDelete(null);
      } catch (e: unknown) {
        setLoadError(presentError(e).headline);
      } finally {
        setDeleting(false);
      }
    })();
  }, [pendingDelete]);

  return (
    <div style={{ height: "100%", overflowY: "auto", background: "var(--bg)" }}>
      <div style={{ maxWidth: 560, margin: "0 auto", padding: 24 }}>
        <div
          onDragEnter={onDropZoneDragEnter}
          onDragOver={onDropZoneDragOver}
          onDragLeave={onDropZoneDragLeave}
          onDrop={onDropZoneDrop}
          style={{
            borderRadius: 10, padding: 10, margin: -10, marginBottom: 8,
            border: `2px dashed ${dragOver ? "var(--accent)" : "transparent"}`,
            background: dragOver ? "var(--panel2)" : "transparent",
            transition: "border-color .12s, background .12s",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 4 }}>
            <div style={{ fontSize: 18, color: "var(--t1)", fontWeight: 500 }}>Sources</div>
            <AddSourceButton busy={uploading} onUploadDocument={() => inputRef.current?.click()} onUploadAudio={() => audioInputRef.current?.click()} onUploadVideo={() => videoInputRef.current?.click()} />
          </div>
          <div style={{ fontSize: 13, color: dragOver ? "var(--accent)" : "var(--t3)" }}>
            {dragOver
              ? "Drop to upload — PDF, DOCX, PPTX, XLSX, MP3, WAV, M4A, MP4, or MOV"
              : <>Add sources here — ask questions about them in <b>Chat</b>, alongside your meeting notes. Drag a file onto this area, or use <b>+ Add Source</b>.</>}
          </div>
        </div>
        <input ref={inputRef} type="file" accept={ACCEPT} style={{ display: "none" }}
          onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }} disabled={uploading} />
        <input ref={audioInputRef} type="file" accept={AUDIO_ACCEPT} style={{ display: "none" }}
          onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }} disabled={uploading} />
        <input ref={videoInputRef} type="file" accept={VIDEO_ACCEPT} style={{ display: "none" }}
          onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }} disabled={uploading} />
        {loadError && <div role="alert" style={{ marginTop: 10, fontSize: 12, color: "var(--danger)" }}>⚠ {loadError}</div>}
        {pendingDuplicate && (
          <DuplicatePrompt pending={pendingDuplicate} busy={uploading} onReplace={onReplaceDuplicate} onKeep={onKeepExisting} />
        )}
        <div style={{ fontSize: 11, color: "var(--t3)", textTransform: "uppercase", letterSpacing: ".04em", margin: "20px 0 8px" }}>
          Sources ({docs.length})
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {docs.map((d) => <DocumentRow key={d.id} doc={d} onDeleteClick={onDeleteClick} />)}
        </div>
        {docs.length === 0 && <div style={{ fontSize: 12.5, color: "var(--t3)", padding: "6px 2px" }}>No sources yet.</div>}
      </div>
      {pendingDelete && (
        <DeleteConfirmDialog
          filename={pendingDelete.filename}
          busy={deleting}
          onConfirm={onConfirmDelete}
          onCancel={onCancelDelete}
        />
      )}
    </div>
  );
}

function SourcesTab() {
  return <SourcesPanel />;
}

registerTab("documents", SourcesTab);
// No registerList here anymore — SourcesNav (exported above) is rendered inside Knowledge's own
// panel (workspace.tsx) instead of appearing as its own top-level rail item. The registerTab
// above is unchanged: opening SOURCES_BOARD still opens this exact same center panel.
