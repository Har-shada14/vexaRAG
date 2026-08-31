/**
 * AUTHENTICATION BOUNDARY — replaceable authentication provider
 *
 * CURRENT: Validates Vexa tokens (from existing NextAuth/OAuth)
 * FUTURE: Can be replaced with Enterprise Brain authentication
 *
 * This is the ONLY place that knows HOW authentication works.
 * The rest of the application only knows WHO is authenticated.
 */

import { cookies } from 'next/headers';

/** Normalized authenticated user identity — independent of auth mechanism */
export interface AuthenticatedUser {
  ok: true;
  userId: string | number;
  email: string;
  name?: string;
  isAdmin: boolean;
}

export interface AuthError {
  ok: false;
  status: number;
  error: string;
}

export type CurrentUser = AuthenticatedUser | AuthError;

/**
 * Get the currently authenticated user by validating the Vexa token.
 *
 * This is a SERVER-ONLY function. It:
 * 1. Reads the vexa-token from httpOnly cookies (cannot be accessed by JavaScript)
 * 2. Validates the token through Vexa's admin-api
 * 3. Returns the trusted Vexa identity or an error
 * 4. Never returns unvalidated client data
 *
 * SECURITY:
 * - httpOnly cookies cannot be read by JavaScript
 * - Validation happens server-side, not client-side
 * - Token secret never exposed to frontend
 * - Email/userId come from Vexa, not from browser
 */
export async function getCurrentAuthenticatedUser(): Promise<CurrentUser> {
  try {
    const cookieStore = await cookies();
    const vexaToken = cookieStore.get('vexa-token')?.value;

    if (!vexaToken) {
      return {
        ok: false,
        status: 401,
        error: 'Not authenticated — no vexa-token cookie found',
      };
    }

    // Validate the token through Vexa's admin-api
    // This is the GATEWAY to trusted identity — the ONLY place we trust it
    const validatedUser = await validateVexaToken(vexaToken);

    if (!validatedUser.ok) {
      return validatedUser;
    }

    return {
      ok: true,
      userId: validatedUser.userId,
      email: validatedUser.email,
      name: validatedUser.name,
      isAdmin: validatedUser.isAdmin,
    };
  } catch (err) {
    const e = err as Error;
    return {
      ok: false,
      status: 503,
      error: `Authentication check failed: ${e.message}`,
    };
  }
}

/**
 * Validate a Vexa token through the admin-api's internal validation edge.
 *
 * This mirrors the existing pattern in adminApi.ts (validateAuthToken).
 * It uses X-Internal-Secret to validate the token and get the trusted identity.
 */
async function validateVexaToken(
  token: string
): Promise<AuthenticatedUser | AuthError> {
  try {
    const adminApiUrl = (process.env.VEXA_ADMIN_API_URL || '').replace(/\/$/, '');
    const internalSecret = process.env.VEXA_INTERNAL_API_SECRET || '';

    if (!adminApiUrl || !internalSecret) {
      return {
        ok: false,
        status: 503,
        error: 'Auth validation not configured (VEXA_ADMIN_API_URL / VEXA_INTERNAL_API_SECRET)',
      };
    }

    const res = await fetch(`${adminApiUrl}/internal/validate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Internal-Secret': internalSecret,
      },
      body: JSON.stringify({ token }),
      cache: 'no-store',
      signal: AbortSignal.timeout(8000),
    });

    if (res.status === 401) {
      return {
        ok: false,
        status: 401,
        error: 'Token invalid or expired',
      };
    }

    if (!res.ok) {
      return {
        ok: false,
        status: res.status,
        error: `Vexa admin-api returned ${res.status}`,
      };
    }

    const data = (await res.json()) as {
      user_id?: string | number;
      email?: string;
      name?: string;
      is_admin?: boolean;
    };

    if (!data.user_id || !data.email) {
      return {
        ok: false,
        status: 502,
        error: 'Token validation returned incomplete identity',
      };
    }

    return {
      ok: true,
      userId: data.user_id,
      email: data.email,
      name: data.name,
      isAdmin: data.is_admin === true,
    };
  } catch (err) {
    const e = err as Error;
    return {
      ok: false,
      status: 503,
      error: e.name === 'TimeoutError' ? 'Vexa validation timeout' : e.message,
    };
  }
}
