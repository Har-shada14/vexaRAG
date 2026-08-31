/**
 * GET /api/auth/me — Current authenticated user
 *
 * Uses the authentication boundary (getCurrentAuthenticatedUser) to:
 * 1. Read vexa-token from httpOnly cookies (server-side only)
 * 2. Validate token through Vexa admin-api
 * 3. Return trusted user identity (userId, email, name, isAdmin)
 *
 * SECURITY:
 * - Cookies are httpOnly (JavaScript cannot access)
 * - Validation happens server-side (not client-side)
 * - Identity comes from Vexa, not from browser
 * - Cannot be spoofed by client
 */
import { NextResponse } from "next/server";
import { getCurrentAuthenticatedUser } from "@/lib/auth-context";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

export async function GET() {
  const user = await getCurrentAuthenticatedUser();

  if (!user.ok) {
    return NextResponse.json(
      { authenticated: false, error: user.error },
      { status: user.status, headers: NO_STORE }
    );
  }

  return NextResponse.json(
    {
      authenticated: true,
      user: {
        userId: user.userId,
        email: user.email,
        name: user.name ?? null,
        isAdmin: user.isAdmin,
      },
    },
    { status: 200, headers: NO_STORE }
  );
}
