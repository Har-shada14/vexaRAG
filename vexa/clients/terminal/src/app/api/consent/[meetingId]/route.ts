/** GET/POST /api/consent/{meetingId} — proxies this product's per-meeting Allow/Deny consent
 *  decision to the `projects` custom-backend service (PROJECTS_SERVICE_URL, default
 *  http://127.0.0.1:9102). This is the enforcement gate every downstream custom-backend service
 *  (notes-generation, email-sender, …) checks before acting on a meeting's transcript — see
 *  projects/app/main.py's GET /consent/{id}/gate.
 *
 *  Identity is resolved server-side from the vexa-token auth cookie (currentUser(), same
 *  ownership seam as /api/tokens) — the client never supplies its own user id (P20).
 */
import { NextResponse } from "next/server";
import { currentUser } from "../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function projectsBase(): string {
  return (process.env.PROJECTS_SERVICE_URL || "http://127.0.0.1:9102").replace(/\/+$/, "");
}

export async function GET(_request: Request, ctx: { params: Promise<{ meetingId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { meetingId } = await ctx.params;
  try {
    const r = await fetch(`${projectsBase()}/consent/${encodeURIComponent(meetingId)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Consent service timed out" : "Consent service unreachable" }, { status: 502, headers: NO_STORE });
  }
}

export async function POST(request: Request, ctx: { params: Promise<{ meetingId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { meetingId } = await ctx.params;
  const body = (await request.json().catch(() => null)) as { decision?: string } | null;
  if (body?.decision !== "allow" && body?.decision !== "deny") {
    return NextResponse.json({ error: "decision must be 'allow' or 'deny'" }, { status: 400, headers: NO_STORE });
  }

  try {
    const r = await fetch(`${projectsBase()}/consent/${encodeURIComponent(meetingId)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // user_id comes from the VALIDATED server-side identity — never from the client body (P20).
      body: JSON.stringify({ user_id: String(me.userId), decision: body.decision }),
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Consent service timed out" : "Consent service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
