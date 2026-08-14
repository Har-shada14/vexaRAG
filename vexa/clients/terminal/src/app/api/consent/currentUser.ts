/** Resolve the logged-in user's identity from the auth cookie — the ONE ownership seam for the
 *  /api/consent routes. Mirrors app/api/tokens/currentUser.ts exactly: the `vexa-token` auth
 *  cookie is validated against admin-api's internal oracle (`POST /internal/validate`), and the
 *  VALIDATED {user_id, email} is what a consent decision is recorded under — NEVER anything the
 *  client sends (P20). The `vexa-user-info` cookie is deliberately ignored (display-only).
 */
import { cookies } from "next/headers";
import { AUTH_COOKIE, validateAuthToken } from "../auth/adminApi";

export type CurrentUser =
  | { ok: true; userId: string | number; email: string }
  | { ok: false; status: number; error: string };

export async function currentUser(): Promise<CurrentUser> {
  let token: string | undefined;
  try {
    token = (await cookies()).get(AUTH_COOKIE)?.value;
  } catch {
    /* outside a request scope */
  }
  if (!token) return { ok: false, status: 401, error: "Not authenticated" };

  return validateAuthToken(token);
}
