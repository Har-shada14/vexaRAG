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
  const [serviceHealth, setServiceHealth] = useState<"unknown" | "healthy" | "unhealthy">("unknown");
  const [regenerating, setRegenerating] = useState(false);
  const [emailStatus, setEmailStatus] = useState<EmailStatus | null>(null);
  const [sendingEmail, setSendingEmail] = useState(false);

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

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const r = await fetch("/api/health/notes-generation", { cache: "no-store" });
        if (r.ok) {
          const data = await r.json().catch(() => null);
          setServiceHealth(data?.status === "ok" ? "healthy" : "unhealthy");
        } else {
          setServiceHealth("unhealthy");
        }
      } catch {
        setServiceHealth("unhealthy");
      }
    };
    void checkHealth();
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const loadEmailStatus = async () => {
      try {
        const r = await fetch(`/api/email-status/${encodeURIComponent(meetingId)}`, { cache: "no-store" });
        const body: unknown = r.ok ? await r.json().catch(() => null) : null;
        if (body && typeof body === "object" && typeof (body as EmailStatus).overall_status === "string") {
          setEmailStatus(body as EmailStatus);
        }
      } catch {
        /* silent */
      }
    };
    void loadEmailStatus();
  }, [meetingId]);

  const regenerateNotes = async () => {
    setRegenerating(true);
    try {
      const r = await fetch(`/api/notes/${encodeURIComponent(meetingId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ regenerate: true }),
      });
      if (r.ok) {
        const notes = await r.json();
        setState({ status: "present", notes });
      } else {
        const err = await r.json().catch(() => ({}) as { error?: string });
        setState({ status: "error", message: err.error || "Failed to regenerate notes" });
      }
    } catch {
      setState({ status: "error", message: "Could not regenerate notes" });
    } finally {
      setRegenerating(false);
    }
  };

  const sendEmail = async () => {
    if (!emailStatus) return;
    setSendingEmail(true);
    try {
      const sendResp = await fetch(`/api/send-email/${encodeURIComponent(meetingId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ platform: "teams", user_id: 1 }),
      });
      console.log("Email send response:", sendResp.status, sendResp.statusText);

      await new Promise(r => setTimeout(r, 1000));

      const r = await fetch(`/api/email-status/${encodeURIComponent(meetingId)}`, { cache: "no-store" });
      const data = await r.json().catch(() => null);
      console.log("Email status after send:", data);
      if (data && typeof data === "object" && typeof (data as EmailStatus).overall_status === "string") {
        setEmailStatus(data as EmailStatus);
      }
    } catch (error) {
      console.error("Send email error:", error);
    } finally {
      setSendingEmail(false);
    }
  };

  return (
    <div style={{ width: "100%", height: "100%", overflow: "auto", padding: "24px 28px", boxSizing: "border-box" }}>
      <div style={{ marginBottom: 16, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
        {/* LEFT: Notes Status */}
        <div style={{ padding: "10px 12px", borderRadius: 8, background: state.status === "present" ? "rgba(34,197,94,0.08)" : "rgba(239,68,68,0.08)", border: state.status === "present" ? "1px solid rgba(34,197,94,0.2)" : "1px solid rgba(239,68,68,0.2)" }}>
          {state.status === "present" && (
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 500, color: "#22c55e" }}>
              <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#22c55e" }} />
              Notes generated
            </div>
          )}
          {state.status === "absent" && (
            <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
              <span style={{ color: "var(--t3)", fontWeight: 500 }}>No notes yet</span>
              <button onClick={regenerateNotes} disabled={regenerating} style={{ padding: "3px 8px", borderRadius: 4, border: "1px solid var(--accent)", background: "var(--accent)", color: "white", fontSize: 11, cursor: regenerating ? "default" : "pointer", opacity: regenerating ? 0.5 : 1 }}>
                {regenerating ? "Generating…" : "Generate"}
              </button>
            </div>
          )}
          {state.status === "error" && (
            <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
              <span style={{ color: "var(--danger)", fontWeight: 500 }}>Failed to generate</span>
              <button onClick={regenerateNotes} disabled={regenerating} style={{ padding: "3px 8px", borderRadius: 4, border: "1px solid var(--danger)", background: "transparent", color: "var(--danger)", fontSize: 11, cursor: regenerating ? "default" : "pointer", opacity: regenerating ? 0.5 : 1 }}>
                {regenerating ? "Retrying…" : "Retry"}
              </button>
            </div>
          )}
        </div>

        {/* RIGHT: Email Status */}
        <div style={{ padding: "10px 12px", borderRadius: 8, background: "rgba(107,114,128,0.08)", border: "1px solid rgba(107,114,128,0.2)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
            <span style={{ color: "var(--t3)", fontWeight: 500 }}>Send email to attendees</span>
            <button onClick={sendEmail} disabled={sendingEmail} style={{ padding: "3px 8px", borderRadius: 4, border: "1px solid var(--accent)", background: "var(--accent)", color: "white", fontSize: 11, cursor: sendingEmail ? "default" : "pointer", opacity: sendingEmail ? 0.6 : 1 }}>
              {sendingEmail ? "Sending…" : "Send"}
            </button>
          </div>
        </div>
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
        <div style={{ color: "var(--danger)", fontSize: 13, lineHeight: 1.6 }}>
          <div>Notes cannot be generated. The transcript is inaccessible.</div>
          <div style={{ marginTop: 8, fontSize: 12, color: "var(--t3)" }}>Contact support for help.</div>
        </div>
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
      if (body && typeof body === "object" && typeof (body as EmailStatus).overall_status === "string") {
        setStatus(body as EmailStatus);
      }
    } catch {
      /* silent — widget loads independently */
    }
  };

  useEffect(() => { void load(); }, [meetingId]);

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

  if (!status) return null;
  if (status.overall_status === "skipped_consent_denied") return null;

  const ok = status.overall_status === "sent";
  const notSent = status.overall_status === "not_sent";
  const failedRecipients = (status.recipients || []).filter((r) => r.status !== "sent");

  return (
    <div style={{ marginTop: 18, padding: "10px 12px", borderRadius: 8, background: "var(--panel)", border: `1px solid ${ok ? "var(--line)" : notSent ? "var(--line)" : "var(--danger)"}` }}>
      {ok && (
        <div style={{ fontSize: 12.5, color: "var(--t1)" }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#22c55e" }} />
            <strong>Email sent successfully ✓</strong>
          </span>
          <div style={{ fontSize: 11.5, color: "var(--t3)", marginLeft: 14 }}>
            Sent to {status.sent_count} attendee{status.sent_count === 1 ? "" : "s"}
            {status.last_attempt_at && <> &middot; {new Date(status.last_attempt_at).toLocaleString()}</>}
          </div>
        </div>
      )}

      {notSent && (
        <div>
          <div style={{ fontSize: 12.5, color: "var(--t3)", marginBottom: 8 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <span style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--t3)" }} />
              Email not sent yet
            </span>
          </div>
          <button
            onClick={() => retry()}
            disabled={retrying !== null}
            style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid var(--accent)", background: "var(--accent)", color: "white", fontSize: 12, fontWeight: 500, cursor: retrying ? "default" : "pointer", opacity: retrying ? 0.6 : 1, transition: "opacity 0.2s" }}
          >
            {retrying === "*" ? "Sending…" : "Send Email to Attendees"}
          </button>
        </div>
      )}

      {!ok && !notSent && (
        <div>
          <div style={{ fontSize: 12.5, color: "var(--danger)", marginBottom: 8, display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--danger)" }} />
            Email delivery failed
          </div>
          <div style={{ fontSize: 11.5, color: "var(--t3)", marginBottom: 8, marginLeft: 14 }}>
            {status.sent_count} of {status.total_recipients} attendees reached
          </div>
          {failedRecipients.map((r) => (
            <div key={r.email} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11.5, color: "var(--t3)", marginBottom: 6, marginLeft: 14 }}>
              <span>{r.email}</span>
              <span style={{ fontSize: 10.5, color: "var(--danger)" }}>({r.status.replace("failed_", "")})</span>
              <button
                onClick={() => retry(r.email)}
                disabled={retrying !== null}
                style={{ padding: "2px 8px", borderRadius: 4, border: "1px solid var(--line)", background: "var(--panel2)", color: "var(--t1)", fontSize: 10, cursor: retrying ? "default" : "pointer", opacity: retrying === r.email ? 0.6 : 1 }}
              >
                {retrying === r.email ? "Retrying…" : "Retry"}
              </button>
            </div>
          ))}
          <button
            onClick={() => retry()}
            disabled={retrying !== null}
            style={{ marginTop: 8, padding: "6px 12px", borderRadius: 6, border: "1px solid var(--danger)", background: "transparent", color: "var(--danger)", fontSize: 12, fontWeight: 500, cursor: retrying ? "default" : "pointer", opacity: retrying ? 0.6 : 1 }}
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
  const [emailSent, setEmailSent] = useState<boolean | null>(null);

  useEffect(() => {
    const checkEmailStatus = async () => {
      try {
        const r = await fetch(`/api/email-status/${encodeURIComponent(native)}`, { cache: "no-store" });
        const data: unknown = r.ok ? await r.json().catch(() => null) : null;
        if (data && typeof data === "object" && (data as EmailStatus).overall_status) {
          const status = (data as EmailStatus).overall_status;
          setEmailSent(status === "sent" || status === "partially_sent");
        }
      } catch {
        /* silent */
      }
    };
    void checkEmailStatus();
  }, [native]);

  return (
    <button onClick={nav.onClick} onDoubleClick={nav.onDoubleClick} title="View generated notes for this meeting"
      style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", borderRadius: 999,
        background: "var(--panel)", border: "1px solid var(--line)", color: "var(--t1)", fontSize: 11.5, fontWeight: 600,
        cursor: "pointer", flex: "none" }}
      onMouseEnter={(e) => { e.currentTarget.style.background = "var(--panel2)"; e.currentTarget.style.borderColor = "var(--line2)"; }}
      onMouseLeave={(e) => { e.currentTarget.style.background = "var(--panel)"; e.currentTarget.style.borderColor = "var(--line)"; }}>
      Notes
      {emailSent === true && <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#22c55e" }} title="Email sent to attendees" />}
    </button>
  );
}

registerTab("notes", NotesTab);
