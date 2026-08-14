"use client";
/** Generated meeting notes — a new, separate tab pulling from the custom-backend
 *  `notes-generation` service (via `/api/notes/{meetingId}`), reached from the meeting page the
 *  same way the transcript "RECAP" view is reached (a chip in `MeetingTab`'s header — see
 *  `NotesLinkChip`, wired in `meeting.tsx`). This is a SEPARATE product feature from Vexa's own
 *  kg/ workspace and Knowledge tab — nothing here reads or writes anything under kg/, and nothing
 *  in kg/-backed surfaces (workspace.tsx, the Knowledge list) is touched by this file.
 */
import { useEffect, useState, type CSSProperties } from "react";
import { registerTab, type TabProps } from "../contributions";
import { type TabDescriptor } from "../workbench/layout";
import { usePreviewPinTab } from "./previewPinTab";

interface ActionItem {
  item: string;
  owner: string | null;
}

interface RecipientStatus {
  email: string;
  status: string; // "sent" | "failed_bad_recipient" | "failed_transient" | "failed_auth"
  error: string | null;
  attempts: number;
  updated_at: string;
}

interface EmailStatus {
  meeting_id: string;
  overall_status: string; // "not_sent" | "sent" | "partially_sent" | "failed" | "skipped_consent_denied"
  total_recipients: number;
  sent_count: number;
  subject: string | null;
  last_attempt_at: string | null;
  recipients: RecipientStatus[];
  can_retry: boolean;
}

interface NotesData {
  meeting_id: string;
  platform: string;
  summary: string;
  decisions: string[];
  action_items: ActionItem[];
  model_used: string;
  generated_at: string;
}

type NotesState =
  | { status: "loading" }
  | { status: "absent" }
  | { status: "error"; message: string }
  | { status: "present"; notes: NotesData };

const sectionTitle: CSSProperties = {
  fontSize: 11, color: "var(--t3)", textTransform: "uppercase", letterSpacing: ".05em",
  fontWeight: 600, margin: "0 0 8px",
};

/** Exported (additive — no runtime behavior change) so the behavioral test can render it directly,
 *  the same convention meeting.tsx uses for BotControls/meetingHeaderState. */
export function NotesTab({ params }: TabProps) {
  const meetingId = params.meetingId as string;
  const [state, setState] = useState<NotesState>({ status: "loading" });

  useEffect(() => {
    let alive = true;
    setState({ status: "loading" });
    void (async () => {
      try {
        const r = await fetch(`/api/notes/${encodeURIComponent(meetingId)}`, { cache: "no-store" });
        if (!alive) return;
        if (r.status === 404) { setState({ status: "absent" }); return; }
        if (!r.ok) {
          const body = await r.json().catch(() => ({}) as { error?: string });
          setState({ status: "error", message: body.error || `Notes service returned ${r.status}` });
          return;
        }
        setState({ status: "present", notes: (await r.json()) as NotesData });
      } catch {
        if (alive) setState({ status: "error", message: "Could not reach the notes service" });
      }
    })();
    return () => { alive = false; };
  }, [meetingId]);

  return (
    <div style={{ width: "100%", height: "100%", overflow: "auto", padding: "24px 28px", boxSizing: "border-box" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 20 }}>
        <span style={{ fontSize: 10.5, color: "var(--t3)", textTransform: "uppercase", letterSpacing: ".07em", fontWeight: 600 }}>Generated notes</span>
        <span style={{ flex: 1, height: 1, background: "var(--line)" }} />
      </div>

      {state.status === "loading" && <div style={{ color: "var(--t3)", fontSize: 13 }}>Loading…</div>}

      {state.status === "absent" && (
        <div style={{ color: "var(--t3)", fontSize: 13, lineHeight: 1.6, maxWidth: 480 }}>
          No notes generated yet for this meeting. Notes are generated automatically once the
          meeting completes — no manual trigger needed, and it works the same whether the bot was
          auto-joined or sent manually.
        </div>
      )}

      {state.status === "error" && (
        <div style={{ color: "var(--danger)", fontSize: 13 }}>{state.message}</div>
      )}

      {state.status === "present" && (
        <>
          <section style={{ marginBottom: 22 }}>
            <h3 style={sectionTitle}>Summary</h3>
            <p style={{ fontSize: 13.5, color: "var(--t1)", lineHeight: 1.6, whiteSpace: "pre-wrap", margin: 0 }}>
              {state.notes.summary}
            </p>
          </section>

          <section style={{ marginBottom: 22 }}>
            <h3 style={sectionTitle}>Decisions</h3>
            {state.notes.decisions.length === 0 ? (
              <div style={{ fontSize: 12.5, color: "var(--t3)" }}>No decisions recorded.</div>
            ) : (
              <ul style={{ margin: 0, paddingLeft: 20 }}>
                {state.notes.decisions.map((d, i) => (
                  <li key={i} style={{ fontSize: 13.5, color: "var(--t1)", marginBottom: 6, lineHeight: 1.5 }}>{d}</li>
                ))}
              </ul>
            )}
          </section>

          <section style={{ marginBottom: 10 }}>
            <h3 style={sectionTitle}>Action items</h3>
            {state.notes.action_items.length === 0 ? (
              <div style={{ fontSize: 12.5, color: "var(--t3)" }}>No action items recorded.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {state.notes.action_items.map((a, i) => (
                  <div key={i} style={{ display: "flex", alignItems: "flex-start", gap: 8, padding: "8px 10px", borderRadius: 8, background: "var(--panel)", border: "1px solid var(--line)" }}>
                    <span style={{ width: 6, height: 6, borderRadius: "50%", background: "var(--accent)", marginTop: 5, flex: "none" }} />
                    <div style={{ fontSize: 13, color: "var(--t1)", lineHeight: 1.5 }}>
                      {a.item}
                      {a.owner && <span style={{ marginLeft: 8, fontSize: 11, color: "var(--t3)", fontFamily: "var(--mono)" }}>— {a.owner}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div style={{ marginTop: 18, fontSize: 10.5, color: "var(--t3)" }}>
            Generated {new Date(state.notes.generated_at).toLocaleString()} · model {state.notes.model_used}
          </div>

          <EmailStatusWidget meetingId={meetingId} />
        </>
      )}
    </div>
  );
}

/** The meeting page's true current state of notes-emailing — not yet sent / sent / partially
 *  sent / failed, with a manual Retry for anything short of fully sent. Lives inside NotesTab
 *  (rendered only once notes actually exist) since "email the notes" has nothing to show until
 *  there are notes to email. */
function EmailStatusWidget({ meetingId }: { meetingId: string }) {
  const [status, setStatus] = useState<EmailStatus | null>(null);
  const [retrying, setRetrying] = useState<string | null>(null); // email being retried, or "*" for all

  const load = async () => {
    try {
      const r = await fetch(`/api/email-status/${encodeURIComponent(meetingId)}`, { cache: "no-store" });
      const body: unknown = r.ok ? await r.json().catch(() => null) : null;
      // Defensive shape check, not just an ok/status check — a shared test fetch mock (or any
      // caller returning 200 with an unrelated body) must never reach the recipients.filter below.
      if (body && typeof body === "object" && typeof (body as EmailStatus).overall_status === "string") {
        setStatus(body as EmailStatus);
      }
    } catch {
      /* silent — this widget is supplementary to the notes content above it */
    }
  };

  useEffect(() => { void load(); }, [meetingId]);

  if (!status || status.overall_status === "not_sent" || status.overall_status === "skipped_consent_denied") return null;

  const retry = async (email?: string) => {
    setRetrying(email || "*");
    try {
      await fetch(`/api/email-status/${encodeURIComponent(meetingId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(email ? { email } : {}),
      });
      await load();
    } finally {
      setRetrying(null);
    }
  };

  const ok = status.overall_status === "sent";
  const failedRecipients = (status.recipients || []).filter((r) => r.status !== "sent");

  return (
    <div style={{ marginTop: 18, padding: "10px 12px", borderRadius: 8, background: "var(--panel)", border: `1px solid ${ok ? "var(--line)" : "var(--danger)"}` }}>
      {ok ? (
        <div style={{ fontSize: 12.5, color: "var(--t1)" }}>
          Notes emailed to attendees &#10003; Sent to {status.sent_count} attendee{status.sent_count === 1 ? "" : "s"}
          {status.last_attempt_at && <> &middot; {new Date(status.last_attempt_at).toLocaleString()}</>}
        </div>
      ) : (
        <div>
          <div style={{ fontSize: 12.5, color: "var(--danger)", marginBottom: 6 }}>
            Email failed to send ({status.sent_count}/{status.total_recipients} attendees reached)
          </div>
          {failedRecipients.map((r) => (
            <div key={r.email} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11.5, color: "var(--t3)", marginBottom: 4 }}>
              <span>{r.email} — {r.status.replace("failed_", "")}</span>
              <button
                onClick={() => retry(r.email)}
                disabled={retrying !== null}
                style={{ padding: "2px 8px", borderRadius: 6, border: "1px solid var(--line)", background: "var(--panel2)", color: "var(--t1)", fontSize: 11, cursor: retrying ? "default" : "pointer" }}
              >
                {retrying === r.email ? "Retrying…" : "Retry"}
              </button>
            </div>
          ))}
          <button
            onClick={() => retry()}
            disabled={retrying !== null}
            style={{ marginTop: 4, padding: "3px 10px", borderRadius: 6, border: "1px solid var(--line)", background: "var(--panel2)", color: "var(--t1)", fontSize: 11.5, cursor: retrying ? "default" : "pointer" }}
          >
            {retrying === "*" ? "Retrying…" : "Retry all failed"}
          </button>
        </div>
      )}
    </div>
  );
}

const notesTabFor = (native: string): TabDescriptor => ({ id: `notes:${native}`, title: "Notes", kind: "notes", params: { meetingId: native } });

/** The meeting-page entry point — same slot/shape as `ConsentChip`/`ShareSessionButton`
 *  (meeting.tsx header row), reached the same way the transcript "RECAP" view is reached. */
export function NotesLinkChip({ native }: { native: string }) {
  const nav = usePreviewPinTab<HTMLButtonElement>(notesTabFor(native));
  return (
    <button onClick={nav.onClick} onDoubleClick={nav.onDoubleClick} title="View generated notes for this meeting"
      style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", borderRadius: 999,
        background: "var(--panel)", border: "1px solid var(--line)", color: "var(--t1)", fontSize: 11.5, fontWeight: 600,
        cursor: "pointer", flex: "none" }}
      onMouseEnter={(e) => { e.currentTarget.style.background = "var(--panel2)"; e.currentTarget.style.borderColor = "var(--line2)"; }}
      onMouseLeave={(e) => { e.currentTarget.style.background = "var(--panel)"; e.currentTarget.style.borderColor = "var(--line)"; }}>
      Notes
    </button>
  );
}

registerTab("notes", NotesTab);
