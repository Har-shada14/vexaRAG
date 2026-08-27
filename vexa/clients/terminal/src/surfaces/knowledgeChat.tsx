"use client";
/** Chat — ask questions answered from BOTH uploaded documents (Documents tab) and meeting
 *  notes, via the custom-backend `knowledge-base` service's scope-resolved RAG (/api/knowledge-
 *  base/chat). Registered as its own top-level rail item, a sibling of "Documents" and
 *  "Knowledge" — NOT the same surface as Vexa's own native in-meeting chat (surfaces/chat.tsx,
 *  the right-rail agent chat), which this deliberately never touches; different id ("kbChat"
 *  vs "chat"), different file, different kind string, so there is no registration collision.
 *
 *  Scope resolution happens server-side (date/name references in the question text) — this UI
 *  has no manual scope picker. When the backend can't resolve to one meeting/document, it
 *  returns `candidates` and this renders them as checkboxes + a free-text fallback, per the
 *  same message so the user can pick without retyping the question.
 *
 *  ChatGPT-style threads: a left conversation list ("+ New Chat" + past threads) and a right
 *  active-thread panel, both backed by conversation_id — grouping is entirely server-side
 *  (GET /chat/conversations, GET/DELETE /chat/conversations/{id}); this component just tracks
 *  which conversation_id is active and echoes it on every /chat call to continue that thread.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useService } from "../platform";
import { LayoutServiceId, type TabDescriptor } from "../workbench/layout";
import { registerList, registerTab } from "../contributions";
import { Icon, Checkbox } from "../ui-kit";
import { startStreamingDictation, type StreamingDictation } from "../ui-kit/micDictation";
import { usePreviewPinTab } from "./previewPinTab";
import { presentError } from "./apiClient";
import {
  deleteChatHistory, deleteConversation, getConversation, listConversations, sendChat,
  type Candidates, type ChatHistoryEntry, type ChatResponse, type Citation, type ConversationSummary,
} from "./chatApi";

const BOARD: TabDescriptor = { id: "board:kbChat", title: "Chat", kind: "kbChat", params: {}, context: null };

// ── left rail entry point ──────────────────────────────────────────────────────────
function ChatNav() {
  const nav = usePreviewPinTab<HTMLButtonElement>(BOARD);
  return (
    <button onClick={nav.onClick} onDoubleClick={nav.onDoubleClick} style={{ display: "flex", alignItems: "center", gap: 8, width: "100%", padding: "8px 9px", borderRadius: 7, border: "1px solid var(--line2)", background: "var(--panel)", color: "var(--t1)", fontSize: 13, cursor: "pointer" }}>
      <Icon name="msg" size={14} />Chat
    </button>
  );
}

function ChatLeft() {
  const layout = useService(LayoutServiceId);
  useEffect(() => { layout.openTab(BOARD); }, [layout]);
  return (
    <div style={{ padding: 8 }}>
      <ChatNav />
      <div style={{ fontSize: 11, color: "var(--t3)", padding: "8px 4px 0" }}>
        Ask about your meetings and documents.
      </div>
    </div>
  );
}

// ── message model ────────────────────────────────────────────────────────────────────
interface AmbiguousState {
  originalQuestion: string;
  // The ORIGINAL question's user bubble id — carried through so that once disambiguation
  // resolves, that already-rendered bubble can be retroactively tagged with the same historyId
  // as the final answer (the ambiguous prompt itself is never persisted, only the resolved pair).
  userMsgId: string;
  candidates: Candidates;
  checkedMeetingIds: Set<string>;
  checkedDocumentIds: Set<string>;
  freeText: string;
  submitting: boolean;
  // Set after an "Other — please specify" submission matched nothing at all (neither the
  // narrowed candidates nor the full known corpus) — shown inline so the user can retry or fall
  // back to a checkbox, instead of the bubble silently vanishing or guessing a scope.
  notFoundText?: string;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "error";
  text: string;
  citations?: Citation[];
  generated?: ChatResponse["generated_document"];
  ambiguous?: AmbiguousState;
  // Present on both bubbles of a persisted Q&A pair (loaded from history, or just answered live)
  // — never on an "ambiguous" prompt, since that intermediate step is never persisted.
  historyId?: string | null;
}

function entryToMessages(e: ChatHistoryEntry): ChatMessage[] {
  return [
    { id: `h-u-${e.id}`, role: "user", text: e.question, historyId: e.id },
    { id: `h-a-${e.id}`, role: "assistant", text: e.answer ?? "", citations: e.citations, historyId: e.id },
  ];
}

function CitationChips({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 6 }}>
      {citations.map((c, i) => (
        <span key={`${c.id}-${i}`} style={{ fontSize: 10.5, padding: "2px 7px", borderRadius: 999, background: "var(--panel2)", border: "1px solid var(--line)", color: "var(--t2)" }}
          title={c.source_type === "meeting" ? "From a meeting" : "From a document"}>
          {c.source_type === "meeting" ? "🗣 " : "📄 "}{c.name}{c.location ? ` — ${c.location}` : ""}
        </span>
      ))}
    </div>
  );
}

function fmtDate(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : ` · ${d.toLocaleDateString()}`;
}

/** The FIRST thing shown for an "ambiguous" response — deliberately just says "meetings" /
 *  "documents" / "meetings or documents", never the candidates' actual content. Everything
 *  content-bearing (title/date/platform only, never a summary) lives one level down, in
 *  CandidateRow via Disambiguation — this line is the friendly headline, not a data dump. */
function ambiguousPromptText(candidates: Candidates): string {
  const hasMeetings = candidates.meetings.length > 0;
  const hasDocuments = candidates.documents.length > 0;
  const noun = hasMeetings && hasDocuments ? "meetings or documents" : hasMeetings ? "meetings" : "documents";
  return `I found a few ${noun} that might match — please select the one you mean:`;
}

/** A candidate option, styled as its own visible "card" rather than a bare checkbox. ui-kit's
 *  shared `Checkbox` (unstyleable from here — no style/className prop) draws its UNCHECKED
 *  border from `--line`, a ~9-10% opacity divider color meant for subtle panel separators —
 *  correct for its usual context, but on THIS message bubble's own `--panel` background a bare
 *  14px checkbox at that contrast is effectively invisible (confirmed: a DOM-level test showed
 *  it mounts and toggles correctly — the bug was never state/wiring, only that nothing on
 *  screen looked clickable). The fix lives here, not in ui-kit (outside this task's file
 *  boundary): wrap each option in its own bordered/backgrounded row so it visibly reads as an
 *  option regardless of the checkbox glyph's own faint outline. */
function CandidateRow({ index, checked, onToggle, icon, label, sub }: {
  index: number; checked: boolean; onToggle: () => void; icon: string; label: string; sub: string;
}) {
  return (
    <label
      onClick={onToggle}
      style={{
        display: "flex", alignItems: "center", gap: 9, fontSize: 12.5, color: "var(--t1)", cursor: "pointer",
        padding: "7px 10px", borderRadius: 7, background: "var(--panel2)",
        border: `1px solid ${checked ? "var(--accent)" : "var(--line2)"}`,
      }}>
      <Checkbox checked={checked} onChange={onToggle} size={16} />
      {/* The number is the OTHER way to pick this one — type it in the free-text box below
          instead of clicking. Must match the backend's own meetings-then-documents order
          exactly (scope.resolve_disambiguation counts positionally against that same order). */}
      <span style={{ fontSize: 11, color: "var(--t3)", flex: "none" }}>{index}.</span>
      <span>{icon} {label}{sub}</span>
    </label>
  );
}

/** Rendered INSIDE a message bubble when the backend returned `candidates` — checkboxes for
 *  each meeting/document candidate, plus a free-text fallback that fuzzy-matches against the
 *  SAME candidates server-side (never the whole universe again). */
function Disambiguation({ state, onResolve }: { state: AmbiguousState; onResolve: (meetingIds: string[], documentIds: string[], freeText: string | null) => void }) {
  const [checkedM, setCheckedM] = useState(state.checkedMeetingIds);
  const [checkedD, setCheckedD] = useState(state.checkedDocumentIds);
  const [freeText, setFreeText] = useState(state.freeText);

  const toggleM = (id: string) => setCheckedM((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const toggleD = (id: string) => setCheckedD((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });

  const hasChecks = checkedM.size > 0 || checkedD.size > 0;

  return (
    <div style={{ marginTop: 8 }}>
      <div style={{ fontSize: 12, color: "var(--t2)", marginBottom: 6 }}>
        Please select the one you mean, or type its number below:
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 8 }}>
        {state.candidates.meetings.map((m, i) => (
          <CandidateRow key={m.id} index={i + 1} checked={checkedM.has(m.id)} onToggle={() => toggleM(m.id)}
            icon="🗣" label={m.title} sub={fmtDate(m.date)} />
        ))}
        {state.candidates.documents.map((d, i) => (
          <CandidateRow key={d.id} index={state.candidates.meetings.length + i + 1} checked={checkedD.has(d.id)} onToggle={() => toggleD(d.id)}
            icon="📄" label={d.filename} sub={fmtDate(d.date)} />
        ))}
      </div>
      <button disabled={!hasChecks || state.submitting} onClick={() => onResolve([...checkedM], [...checkedD], null)}
        style={{ fontSize: 12, padding: "5px 10px", borderRadius: 6, border: "none", marginRight: 8, cursor: hasChecks ? "pointer" : "default", background: hasChecks ? "var(--accent)" : "var(--panel2)", color: hasChecks ? "var(--on-accent)" : "var(--t3)" }}>
        Search selected
      </button>
      <div style={{ fontSize: 11, color: "var(--t3)", marginTop: 10, marginBottom: 4 }}>
        Other — please specify:
      </div>
      <div style={{ display: "flex", gap: 6 }}>
        <input value={freeText} onChange={(e) => setFreeText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && freeText.trim() && !state.submitting) onResolve([], [], freeText.trim()); }}
          placeholder="Type a meeting/document name, or its number (1, 2, …)" disabled={state.submitting}
          style={{ flex: 1, fontSize: 12, padding: "5px 8px", borderRadius: 6, background: "var(--panel)", border: "1px solid var(--line)", color: "var(--t1)", outline: "none" }} />
        <button disabled={!freeText.trim() || state.submitting} onClick={() => onResolve([], [], freeText.trim())}
          style={{ fontSize: 12, padding: "5px 10px", borderRadius: 6, border: "1px solid var(--line)", background: "transparent", color: "var(--t1)", cursor: freeText.trim() ? "pointer" : "default" }}>
          Go
        </button>
      </div>
      {state.notFoundText && (
        <div role="alert" style={{ fontSize: 11.5, color: "var(--danger)", marginTop: 8 }}>
          Nothing matching "{state.notFoundText}" was found in your meetings or documents. Try
          again, or pick one of the options above.
        </div>
      )}
    </div>
  );
}

function MessageBubble({ msg, onResolve, onDelete }: {
  msg: ChatMessage;
  onResolve: (meetingIds: string[], documentIds: string[], freeText: string | null) => void;
  onDelete: (historyId: string) => void;
}) {
  const isUser = msg.role === "user";
  return (
    <div style={{ display: "flex", justifyContent: isUser ? "flex-end" : "flex-start", marginBottom: 10 }}>
      <div style={{
        position: "relative", maxWidth: "84%", padding: "8px 11px", borderRadius: 10, fontSize: 13, lineHeight: 1.5,
        background: isUser ? "var(--accent)" : "var(--panel)",
        color: isUser ? "var(--on-accent)" : msg.role === "error" ? "var(--danger)" : "var(--t1)",
        border: isUser ? "none" : `1px solid ${msg.role === "error" ? "var(--danger)" : "var(--line)"}`,
        whiteSpace: "pre-wrap",
      }}>
        {!isUser && msg.historyId && (
          <button onClick={() => onDelete(msg.historyId as string)} title="Delete this conversation"
            style={{ position: "absolute", top: 4, right: 4, background: "none", border: "none", color: "var(--t3)", cursor: "pointer", padding: 3, display: "flex" }}>
            <Icon name="x" size={11} />
          </button>
        )}
        {msg.text}
        {msg.citations && <CitationChips citations={msg.citations} />}
        {msg.generated && (
          <div style={{ marginTop: 8 }}>
            <a href={`/api/knowledge-base/files/${encodeURIComponent(msg.generated.filename)}`} download
              style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, padding: "5px 10px", borderRadius: 7, background: "var(--panel2)", border: "1px solid var(--line)", color: "var(--accent)", textDecoration: "none", fontWeight: 600 }}>
              <Icon name="file" size={13} />Download {msg.generated.filename}
            </a>
          </div>
        )}
        {msg.ambiguous && <Disambiguation state={msg.ambiguous} onResolve={onResolve} />}
      </div>
    </div>
  );
}

// ── left content panel: conversation list ("+ New Chat" + past threads) ────────────
function fmtWhen(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.toLocaleDateString(undefined, { month: "short", day: "numeric" })} · ${d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}`;
}

function ConversationRow({ conv, active, onSelect, onDelete }: {
  conv: ConversationSummary; active: boolean; onSelect: () => void; onDelete: () => void;
}) {
  return (
    <div onClick={onSelect}
      style={{
        display: "flex", alignItems: "center", gap: 4, padding: "7px 8px", borderRadius: 7, cursor: "pointer",
        background: active ? "var(--panel2)" : "transparent",
        border: `1px solid ${active ? "var(--line2)" : "transparent"}`,
      }}>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 12.5, color: "var(--t1)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={conv.title}>
          {conv.title}
        </div>
        <div style={{ fontSize: 10.5, color: "var(--t3)", marginTop: 1 }}>{fmtWhen(conv.last_updated)}</div>
      </div>
      <button onClick={(e) => { e.stopPropagation(); onDelete(); }} title="Delete conversation"
        style={{ background: "none", border: "none", color: "var(--t3)", cursor: "pointer", padding: 3, display: "flex", flex: "none" }}>
        <Icon name="x" size={12} />
      </button>
    </div>
  );
}

function ConversationsPanel({ conversations, loading, error, activeId, onSelect, onNew, onDelete }: {
  conversations: ConversationSummary[]; loading: boolean; error: string | null; activeId: string | null;
  onSelect: (id: string) => void; onNew: () => void; onDelete: (id: string) => void;
}) {
  return (
    <div style={{ width: 220, flex: "none", borderRight: "1px solid var(--line)", display: "flex", flexDirection: "column", background: "var(--bg)" }}>
      <div style={{ padding: 10 }}>
        <button onClick={onNew}
          style={{ width: "100%", display: "flex", alignItems: "center", justifyContent: "center", gap: 6, padding: "7px 0", borderRadius: 7, border: "1px solid var(--line2)", background: "var(--panel)", color: "var(--t1)", fontSize: 12.5, fontWeight: 600, cursor: "pointer" }}>
          <Icon name="plus" size={13} />New Chat
        </button>
      </div>
      <div style={{ flex: 1, overflowY: "auto", padding: "0 8px 8px", display: "flex", flexDirection: "column", gap: 3 }}>
        {error && <div role="alert" style={{ fontSize: 11, color: "var(--danger)", padding: "4px 6px" }}>⚠ {error}</div>}
        {!loading && conversations.length === 0 && (
          <div style={{ fontSize: 11.5, color: "var(--t3)", padding: "8px 6px" }}>No conversations yet.</div>
        )}
        {conversations.map((c) => (
          <ConversationRow key={c.conversation_id} conv={c} active={c.conversation_id === activeId}
            onSelect={() => onSelect(c.conversation_id)} onDelete={() => onDelete(c.conversation_id)} />
        ))}
      </div>
    </div>
  );
}

// ── main center panel (kind "kbChat") ────────────────────────────────────────────────
/** Exported (additive — no runtime behavior change) so the behavioral test can render it
 *  directly, the same convention notesView.tsx uses for NotesTab/NotesLinkChip. */
export function ChatPanel() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  const [conversationsError, setConversationsError] = useState<string | null>(null);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadLoading, setThreadLoading] = useState(false);
  const [asking, setAsking] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  // Voice input state
  const [mic, setMic] = useState<"idle" | "rec" | "stt">("idle");
  const [micError, setMicError] = useState<string | null>(null);
  const micRef = useRef<StreamingDictation | null>(null);
  const micBaseRef = useRef("");
  const micStartRef = useRef(0);
  // Auto-refresh state
  const [autoRefresh, setAutoRefresh] = useState(true);
  const autoRefreshRef = useRef<NodeJS.Timeout | null>(null);

  useEffect(() => () => { micRef.current?.cancel(); }, []);
  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight }); }, [messages]);

  const refreshConversations = useCallback(async () => {
    try {
      const { conversations: list } = await listConversations();
      setConversations(list);
      setConversationsError(null);
    } catch (e: unknown) {
      setConversationsError(presentError(e).headline);
    }
  }, []);

  // Auto-refresh conversations every 10 seconds
  useEffect(() => {
    if (!autoRefresh) return;
    autoRefreshRef.current = setInterval(() => {
      void refreshConversations();
    }, 10000);
    return () => { if (autoRefreshRef.current) clearInterval(autoRefreshRef.current); };
  }, [autoRefresh, refreshConversations]);

  // Auto-refresh active conversation messages every 15 seconds
  useEffect(() => {
    if (!autoRefresh || !activeConversationId) return;
    const messageRefreshRef = setInterval(() => {
      void selectConversation(activeConversationId);
    }, 15000);
    return () => { clearInterval(messageRefreshRef); };
  }, [autoRefresh, activeConversationId]);

  useEffect(() => { void refreshConversations().finally(() => setConversationsLoading(false)); }, [refreshConversations]);

  const selectConversation = async (id: string) => {
    setActiveConversationId(id);
    setThreadLoading(true);
    try {
      const page = await getConversation(id);
      setMessages(page.entries.flatMap(entryToMessages));
    } catch (e: unknown) {
      setMessages([{ id: `e${Date.now()}`, role: "error", text: presentError(e).headline }]);
    } finally {
      setThreadLoading(false);
    }
  };

  const startNewChat = () => {
    setActiveConversationId(null);
    setMessages([]);
  };

  const deleteConv = async (id: string) => {
    try {
      await deleteConversation(id);
      setConversations((cs) => cs.filter((c) => c.conversation_id !== id));
      if (activeConversationId === id) startNewChat();
    } catch (e: unknown) {
      setConversationsError(presentError(e).headline);
    }
  };

  const deleteMessage = useCallback(async (historyId: string) => {
    try {
      await deleteChatHistory(historyId);
      setMessages((m) => m.filter((x) => x.historyId !== historyId));
      void refreshConversations(); // the deleted row may have been the thread's title/last-updated source
    } catch (e: unknown) {
      setConversationsError(presentError(e).headline);
    }
  }, [refreshConversations]);

  const applyResponse = (resp: ChatResponse, originalQuestion: string, userMsgId?: string) => {
    // Adopt the (possibly just-minted) thread id EAGERLY, including on "ambiguous" — the
    // eventual disambiguation follow-up must echo this SAME id, or it would silently start a
    // second new thread instead of continuing the one the ambiguous question began.
    setActiveConversationId(resp.conversation_id);
    if (resp.status === "ambiguous" && resp.candidates) {
      const candidates = resp.candidates;
      setMessages((m) => [...m, {
        id: `a${Date.now()}`, role: "assistant",
        text: ambiguousPromptText(candidates),
        ambiguous: {
          originalQuestion, userMsgId: userMsgId ?? "", candidates,
          checkedMeetingIds: new Set<string>(), checkedDocumentIds: new Set<string>(), freeText: "", submitting: false,
        },
      }]);
      return;
    }
    const historyId = resp.history_id ?? undefined;
    setMessages((m) => [
      ...(userMsgId ? m.map((x) => (x.id === userMsgId ? { ...x, historyId } : x)) : m),
      {
        id: `a${Date.now()}`, role: "assistant", text: resp.answer ?? "",
        citations: resp.citations, generated: resp.generated_document ?? undefined, historyId,
      },
    ]);
    void refreshConversations(); // a persisted exchange changes this thread's title/last-updated (or creates it)
  };

  const send = async () => {
    const q = question.trim();
    if (!q || asking) return;
    const userMsgId = `u${Date.now()}`;
    setMessages((m) => [...m, { id: userMsgId, role: "user", text: q }]);
    setQuestion("");
    setAsking(true);
    try {
      const resp = await sendChat({ question: q, conversation_id: activeConversationId });
      applyResponse(resp, q, userMsgId);
    } catch (e: unknown) {
      setMessages((m) => [...m, { id: `e${Date.now()}`, role: "error", text: presentError(e).headline }]);
    } finally {
      setAsking(false);
    }
  };

  const resolve = async (meetingIds: string[], documentIds: string[], freeText: string | null, msgId: string, originalQuestion: string, candidates: Candidates, userMsgId: string) => {
    setAsking(true);
    try {
      const resp = freeText
        ? await sendChat({
            question: originalQuestion, conversation_id: activeConversationId, disambiguation_text: freeText,
            candidate_meeting_ids: candidates.meetings.map((m) => m.id),
            candidate_document_ids: candidates.documents.map((d) => d.id),
          })
        : await sendChat({ question: originalQuestion, conversation_id: activeConversationId, meeting_ids: meetingIds, document_ids: documentIds });
      if (resp.status === "not_found") {
        // The "Other — please specify" text matched nothing anywhere — keep the disambiguation
        // bubble (checkboxes + free-text box) up so the user can retry or pick a listed option,
        // rather than removing it and silently proceeding with a guess.
        setMessages((m) => m.map((x) => (x.id === msgId && x.ambiguous
          ? { ...x, ambiguous: { ...x.ambiguous, submitting: false, notFoundText: freeText ?? undefined } }
          : x)));
        return;
      }
      // Replace the ambiguous prompt with the resolved answer, rather than stacking a duplicate.
      setMessages((m) => m.filter((x) => x.id !== msgId));
      applyResponse(resp, originalQuestion, userMsgId);
    } catch (e: unknown) {
      setMessages((m) => [...m, { id: `e${Date.now()}`, role: "error", text: presentError(e).headline }]);
    } finally {
      setAsking(false);
    }
  };

  const toggleMic = async () => {
    if (mic === "stt") return;
    if (mic === "rec") {
      const d = micRef.current;
      micRef.current = null;
      if (!d) { setMic("idle"); return; }
      if (Date.now() - micStartRef.current < 300) { d.cancel(); setMic("idle"); return; }
      setMic("stt");
      try {
        const final = await d.stop();
        const newQuestion = micBaseRef.current ? `${micBaseRef.current} ${final}` : final;
        setQuestion(newQuestion.trim());
      } catch (e) {
        setMicError(e instanceof Error ? e.message : "Transcription failed");
      } finally { setMic("idle"); }
      return;
    }
    try {
      setMicError(null);
      micBaseRef.current = question.trim();
      micStartRef.current = Date.now();
      let silenceDuration = 0;
      const silenceThreshold = 2000; // 2 seconds of silence = stop

      micRef.current = await startStreamingDictation({
        onUpdate: (confirmed, pending) => {
          const dictated = pending ? (confirmed ? `${confirmed} ${pending}` : pending) : confirmed;
          const fullText = micBaseRef.current ? (dictated ? `${micBaseRef.current} ${dictated}` : micBaseRef.current) : dictated;
          setQuestion(fullText);
          silenceDuration = 0;
        },
        onError: (msg) => { setMicError(msg); },
      });
      setMic("rec");

      // Auto-stop after 2 seconds of silence
      const silenceCheck = setInterval(() => {
        if (!micRef.current) {
          clearInterval(silenceCheck);
          return;
        }
        silenceDuration += 100;
        if (silenceDuration >= silenceThreshold) {
          clearInterval(silenceCheck);
          const d = micRef.current;
          micRef.current = null;
          if (d) {
            setMic("stt");
            d.stop()
              .then((final) => {
                const newQuestion = micBaseRef.current ? `${micBaseRef.current} ${final}` : final;
                setQuestion(newQuestion.trim());
                setMic("idle");
              })
              .catch((e) => {
                setMicError(e instanceof Error ? e.message : "Transcription failed");
                setMic("idle");
              });
          }
        }
      }, 100);
    } catch { setMicError("Microphone unavailable — check browser permissions."); }
  };

  return (
    <div style={{ height: "100%", display: "flex", background: "var(--bg)" }}>
      <ConversationsPanel
        conversations={conversations} loading={conversationsLoading} error={conversationsError}
        activeId={activeConversationId}
        onSelect={(id) => void selectConversation(id)}
        onNew={startNewChat}
        onDelete={(id) => void deleteConv(id)}
      />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <div style={{ padding: "12px 16px", borderBottom: "1px solid var(--line)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ fontSize: 15, color: "var(--t1)", fontWeight: 500 }}>Chat</div>
          <button
            onClick={() => setAutoRefresh(!autoRefresh)}
            title={autoRefresh ? "Auto-refresh enabled (every 10s)" : "Auto-refresh disabled"}
            style={{
              background: autoRefresh ? "var(--greenbg)" : "var(--panel2)",
              color: autoRefresh ? "var(--green)" : "var(--t3)",
              border: `1px solid ${autoRefresh ? "var(--green)" : "var(--line2)"}`,
              borderRadius: 6,
              padding: "4px 10px",
              fontSize: 11,
              fontWeight: 600,
              cursor: "pointer"
            }}>
            {autoRefresh ? "🔄 Auto-Refresh ON" : "⏸ Auto-Refresh OFF"}
          </button>
        </div>

        <div ref={scroller} style={{ flex: 1, overflowY: "auto", padding: 16 }}>
          {threadLoading && <div style={{ fontSize: 12, color: "var(--t3)" }}>Loading…</div>}
          {!threadLoading && messages.length === 0 && (
            <div style={{ fontSize: 12.5, color: "var(--t3)", lineHeight: 1.6, maxWidth: 460 }}>
              Ask about a specific meeting or document by name or date, or just ask generally and
              every meeting and document gets searched. Ask to “generate a summary document” to
              draft a new file from what's found.
            </div>
          )}
          {messages.map((m) => (
            <MessageBubble key={m.id} msg={m}
              onDelete={(historyId) => void deleteMessage(historyId)}
              onResolve={(meetingIds, documentIds, freeText) => {
                if (!m.ambiguous) return;
                void resolve(meetingIds, documentIds, freeText, m.id, m.ambiguous.originalQuestion, m.ambiguous.candidates, m.ambiguous.userMsgId);
              }} />
          ))}
          {asking && <div style={{ fontSize: 12, color: "var(--t3)" }}>Thinking…</div>}
        </div>

        <div style={{ padding: 12, borderTop: "1px solid var(--line)" }}>
          {micError && <div style={{ color: "var(--danger)", fontSize: 12, marginBottom: 8 }}>{micError}</div>}
          <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
            <input value={question} onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") void send(); }}
              disabled={asking}
              placeholder="Ask about a meeting, a document, or generate one…"
              style={{ flex: 1, fontSize: 13, padding: "8px 10px", borderRadius: 8, background: "var(--panel)", border: "1px solid var(--line)", color: "var(--t1)", outline: "none", opacity: asking ? 0.6 : 1 }} />
            <button type="button"
              aria-label={mic === "rec" ? "Stop recording" : "Dictate with voice"}
              title={mic === "rec" ? "Recording… (stops after 2 seconds of silence or click to stop)" : mic === "stt" ? "Transcribing…" : "Click to record a question"}
              disabled={asking || mic === "stt"}
              onClick={() => void toggleMic()}
              style={{
                background: mic === "rec" ? "var(--accentbg)" : "transparent",
                color: mic === "rec" ? "var(--accent)" : "var(--t3)",
                border: `1px solid ${mic === "rec" ? "var(--accent)" : "var(--line2)"}`,
                width: 30, height: 30, borderRadius: 8, display: "flex", alignItems: "center", justifyContent: "center",
                cursor: asking || mic === "stt" ? "default" : "pointer", flex: "none", opacity: mic === "stt" ? 0.6 : 1,
              }}>
              {mic === "stt"
                ? <span className="vx-op-spin" style={{ width: 12, height: 12, border: "2px solid var(--line2)", borderTopColor: "var(--t2)", borderRadius: "50%", display: "block" }} />
                : <Icon name="mic" size={15} />}
            </button>
            <button onClick={() => void send()} disabled={!question.trim() || asking}
              style={{ padding: "0 14px", height: 30, borderRadius: 8, border: "none", fontSize: 13, fontWeight: 600, cursor: question.trim() && !asking ? "pointer" : "default", background: question.trim() && !asking ? "var(--accent)" : "var(--panel2)", color: question.trim() && !asking ? "var(--on-accent)" : "var(--t3)" }}>
              Send
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function KnowledgeChatTab() {
  return <ChatPanel />;
}

registerTab("kbChat", KnowledgeChatTab);
registerList({ id: "kbChat", label: "Chat", icon: "msg", order: 36, component: ChatLeft });
