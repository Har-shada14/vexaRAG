/** Resolve the logged-in user's identity from the auth cookie — mirrors app/api/notes/
 *  currentUser.ts and app/api/consent/currentUser.ts exactly. email-sender has no per-user
 *  scoping of its own, but gating the proxy route on a valid session keeps this consistent with
 *  every other custom-backend proxy route in this app — no unauthenticated route can trigger a
 *  real email send.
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
