"use client";
/** Per-meeting Allow/Deny consent chip + dialog — the piece Vexa's own auto-join toggle never
 *  asked: has this meeting's owner allowed the custom product to process (generate notes for /
 *  email out) this meeting's transcript. Mirrors the conditional-chip shape used elsewhere in
 *  meeting.tsx (ConnectedPanel/MeetingDocChip) and reuses ui-kit/Modal for the decision dialog —
 *  a one-shot blocking choice, not persistent content, so a dockview tab would be the wrong tool.
 *
 *  Backed by the `projects` custom-backend service via /api/consent/{meetingId} (see
 *  app/api/consent/[meetingId]/route.ts). This is a SEPARATE product feature from Vexa's own kg/
 *  workspace and Knowledge tab — nothing here reads or writes anything under kg/.
 */
import { useEffect, useState } from "react";
import { Modal } from "../ui-kit/Modal";

type ConsentStatus = "loading" | "needed" | "granted" | "denied" | "error";

interface ConsentResponse {
  status?: "needed" | "granted" | "denied";
  decided_at?: string;
}

async function fetchConsent(native: string): Promise<ConsentResponse | null> {
  try {
    const r = await fetch(`/api/consent/${encodeURIComponent(native)}`, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as ConsentResponse;
  } catch {
    return null;
  }
}

async function postConsent(native: string, decision: "allow" | "deny"): Promise<ConsentResponse | null> {
  try {
    const r = await fetch(`/api/consent/${encodeURIComponent(native)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
    if (!r.ok) return null;
    return (await r.json()) as ConsentResponse;
  } catch {
    return null;
  }
}

const CHIP: Record<Exclude<ConsentStatus, "loading">, { label: string; color: string; bg: string }> = {
  needed: { label: "Consent needed", color: "var(--accent)", bg: "var(--accentbg)" },
  granted: { label: "Consent: Allowed", color: "var(--green)", bg: "var(--greenbg)" },
  denied: { label: "Consent: Denied", color: "var(--danger)", bg: "var(--dangerbg)" },
  error: { label: "Consent unavailable", color: "var(--t3)", bg: "var(--panel2)" },
};

export function ConsentChip({ native }: { native: string }) {
  const [status, setStatus] = useState<ConsentStatus>("loading");
  const [decidedAt, setDecidedAt] = useState<string | undefined>();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    void (async () => {
      const data = await fetchConsent(native);
      if (!alive) return;
      if (!data?.status) { setStatus("error"); return; }
      setStatus(data.status);
      setDecidedAt(data.decided_at);
    })();
    return () => { alive = false; };
  }, [native]);

  const decide = async (decision: "allow" | "deny") => {
    setBusy(true);
    const data = await postConsent(native, decision);
    setBusy(false);
    if (!data?.status) return;
    setStatus(data.status);
    setDecidedAt(data.decided_at);
    setOpen(false);
  };

  if (status === "loading") return null;
  const chip = CHIP[status];

  return (
    <>
      <button onClick={() => setOpen(true)} title="This meeting's data-processing consent"
        style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", borderRadius: 999,
          background: chip.bg, border: `1px solid ${chip.color}`, color: chip.color, fontSize: 11.5, fontWeight: 600,
          letterSpacing: ".02em", cursor: "pointer", flex: "none" }}>
        {chip.label}
      </button>
      {open && (
        <Modal title="Meeting data-processing consent" onClose={() => !busy && setOpen(false)} width={380}>
          <div style={{ fontSize: 12.5, color: "var(--t2)", lineHeight: 1.5, marginBottom: 14 }}>
            Allow this product to generate notes/summaries from this meeting&apos;s transcript and send
            them to attendees by email? Denying blocks both actions for this meeting; you can change
            this decision any time.
            {decidedAt && (
              <div style={{ marginTop: 8, fontSize: 11, color: "var(--t3)" }}>
                Last decided: {new Date(decidedAt).toLocaleString()}
              </div>
            )}
          </div>
          <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
            <button onClick={() => decide("deny")} disabled={busy}
              style={{ padding: "6px 14px", borderRadius: 7, border: "1px solid var(--danger)", background: "transparent",
                color: "var(--danger)", fontSize: 12.5, fontWeight: 600, cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1 }}>
              Deny
            </button>
            <button onClick={() => decide("allow")} disabled={busy}
              style={{ padding: "6px 14px", borderRadius: 7, border: "1px solid var(--accent)", background: "var(--accent)",
                color: "var(--on-accent)", fontSize: 12.5, fontWeight: 600, cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1 }}>
              Allow
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
