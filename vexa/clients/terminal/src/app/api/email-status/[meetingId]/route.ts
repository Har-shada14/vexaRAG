/** GET /api/email-status/{meetingId} — proxies to the custom-backend `email-sender` service's
 *  GET /status/{meetingId} (EMAIL_SENDER_SERVICE_URL, default http://127.0.0.1:9105). Read-only:
 *  the current true state of notes-emailing for this meeting (not yet sent / sent / partially
 *  sent / failed / consent-denied), plus a per-recipient breakdown.
 *
 *  POST /api/email-status/{meetingId} — the meeting page's "Retry" action. Proxies to
 *  POST /send/{meetingId}/retry with an optional `{ email }` body to scope the retry to one
 *  recipient; omitted, email-sender retries every recipient that isn't "sent" yet. Deliberately
 *  does NOT forward platform/user_id — email-sender recovers both from its own last logged send
 *  attempt for this meeting, so a retry never needs the caller to resupply anything about the
 *  original send.
 *
 *  Identity is resolved server-side from the vexa-token auth cookie (currentUser()) — same
 *  ownership seam as /api/notes and /api/consent. email-sender itself has no per-user scoping;
 *  this gate exists so no unauthenticated route can trigger a real send.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function emailSenderBase(): string {
  return (process.env.EMAIL_SENDER_SERVICE_URL || "http://127.0.0.1:9105").replace(/\/+$/, "");
}

export async function GET(_request: Request, ctx: { params: Promise<{ meetingId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { meetingId } = await ctx.params;
  try {
    const r = await fetch(`${emailSenderBase()}/status/${encodeURIComponent(meetingId)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Email service timed out" : "Email service unreachable" }, { status: 502, headers: NO_STORE });
  }
}

export async function POST(request: Request, ctx: { params: Promise<{ meetingId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { meetingId } = await ctx.params;
  const body = (await request.json().catch(() => ({}))) as { email?: string };

  try {
    const r = await fetch(`${emailSenderBase()}/send/${encodeURIComponent(meetingId)}/retry`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body?.email ? { email: body.email } : {}),
      cache: "no-store",
      signal: AbortSignal.timeout(30000), // a retry can involve a real Graph send, not just a lookup
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Email service timed out" : "Email service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
