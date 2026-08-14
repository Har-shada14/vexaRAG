/** GET /api/notes/{meetingId} — proxies to the custom-backend `notes-generation` service's
 *  GET /notes/{meetingId} (NOTES_SERVICE_URL, default http://127.0.0.1:9104). Read-only: this
 *  route never triggers generation (that happens automatically off Vexa's own meeting.completed
 *  webhook — see custom-backend/notes-generation/README.md — or on-demand via that service's own
 *  POST /generate, not exposed through the terminal). A 404 from notes-generation means "not
 *  generated yet", forwarded as-is so the UI can render that state distinctly from an error.
 *
 *  Identity is resolved server-side from the vexa-token auth cookie (currentUser()) — same
 *  ownership seam as /api/consent and /api/tokens.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function notesBase(): string {
  return (process.env.NOTES_SERVICE_URL || "http://127.0.0.1:9104").replace(/\/+$/, "");
}

export async function GET(_request: Request, ctx: { params: Promise<{ meetingId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { meetingId } = await ctx.params;
  try {
    const r = await fetch(`${notesBase()}/notes/${encodeURIComponent(meetingId)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Notes service timed out" : "Notes service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
