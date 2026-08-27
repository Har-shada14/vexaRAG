/** NextAuth config for the terminal's OAuth broker (Google + Microsoft). Kept in its own module because
 *  an App Router `route.ts` may only export HTTP handlers — re-exporting `authOptions` from there fails
 *  Next's route-type check. NextAuth owns ONLY the OAuth dance; the terminal's auth contract is the
 *  httpOnly `vexa-token` + `vexa-user-info` cookies (read by server.mjs's WS proxy, api/proxyAuth.ts,
 *  and api/auth/me). So `signIn` ends by setting those exact cookies, via the SAME find-or-create+mint
 *  path the direct email login uses (findOrCreateUserToken in ../adminApi.ts). Mirrors the production
 *  webapp route, trimmed and reusing our admin client.
 *
 *  Providers self-gate on env presence, so a deploy with no OAuth creds simply exposes no providers
 *  (the email debug login still works). Credentials come from vexa-secrets (see .env.local).
 */
import { type AuthOptions } from "next-auth";
import GoogleProvider from "next-auth/providers/google";
import AzureADProvider from "next-auth/providers/azure-ad";
import CredentialsProvider from "next-auth/providers/credentials";
import { cookies } from "next/headers";
import { AUTH_COOKIE, USER_INFO_COOKIE, findOrCreateUserToken } from "../adminApi";

const isGoogleEnabled = () => !!(process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET);
const isMicrosoftEnabled = () =>
  !!(process.env.MICROSOFT_CLIENT_ID && process.env.MICROSOFT_CLIENT_SECRET);

/** Secure cookies behind HTTPS, mirroring the login route's isSecureRequest(). */
function isSecureRequest(): boolean {
  return (
    (process.env.NEXTAUTH_URL || "").startsWith("https://") ||
    (process.env.TERMINAL_URL || "").startsWith("https://") ||
    process.env.NODE_ENV === "production"
  );
}

export const authOptions: AuthOptions = {
  providers: [
    ...(isGoogleEnabled()
      ? [
          GoogleProvider({
            clientId: process.env.GOOGLE_CLIENT_ID!,
            clientSecret: process.env.GOOGLE_CLIENT_SECRET!,
            authorization: { params: { prompt: "select_account" } },
          }),
        ]
      : []),
    ...(isMicrosoftEnabled()
      ? [
          AzureADProvider({
            id: "microsoft",
            name: "Microsoft",
            clientId: process.env.MICROSOFT_CLIENT_ID!,
            clientSecret: process.env.MICROSOFT_CLIENT_SECRET!,
            tenantId: process.env.MICROSOFT_TENANT_ID || "common",
            authorization: {
              params: {
                prompt: "select_account",
                scope: "openid profile email offline_access Calls.ReadTranscripts",
              },
            },
            async profile(profile, tokens) {
              return {
                id: profile.sub || profile.id,
                name: profile.name,
                email: profile.email,
                image: profile.picture,
                refresh_token: tokens.refresh_token,
              };
            },
          }),
        ]
      : []),
    CredentialsProvider({
      id: "dev",
      name: "Development",
      credentials: { email: { label: "Email", type: "text" } },
      async authorize(credentials) {
        if (!credentials?.email) return null;
        const result = await findOrCreateUserToken(credentials.email.toLowerCase());
        return result.ok ? { id: credentials.email, email: credentials.email, name: credentials.email } : null;
      },
    }),
  ],
  session: { strategy: "jwt" },
  secret: process.env.NEXTAUTH_SECRET || "dev-secret-key-change-in-production",
  // Behind an HTTPS reverse proxy, NextAuth infers secure cookies from the URL; match that.
  useSecureCookies: isSecureRequest(),
  pages: { signIn: "/", error: "/" },
  callbacks: {
    /** The load-bearing step: turn a verified OAuth identity into the terminal's `vexa-token` +
     *  `vexa-user-info` cookies, reusing the admin-api find-or-create+mint flow. Deny on any failure. */
    async signIn({ user, account }) {
      const provider = account?.provider;
      if ((provider !== "google" && provider !== "microsoft") || !user.email) return false;

      const result = await findOrCreateUserToken(user.email.toLowerCase());
      if (!result.ok) {
        // eslint-disable-next-line no-console
        console.error(`[terminal-auth] ${provider} sign-in failed for ${user.email}: ${result.error}`);
        return false;
      }

      const opts = {
        httpOnly: true,
        secure: isSecureRequest(),
        sameSite: "lax" as const,
        maxAge: 60 * 60 * 24 * 30,
        path: "/",
      };
      const cookieStore = await cookies();
      cookieStore.set(AUTH_COOKIE, result.token, opts);
      const displayName = user.name || result.user.name || result.user.email.split("@")[0];
      cookieStore.set(USER_INFO_COOKIE, JSON.stringify({ email: result.user.email, name: displayName }), opts);

      // Store Teams Graph tokens (access + refresh) for speaker enrichment (post-meeting Graph API matching)
      if (provider === "microsoft" && account?.access_token) {
        try {
          const meetingApiUrl = process.env.NEXT_PUBLIC_MEETING_API_URL || "http://localhost:18080";
          const tokenPayload: { access_token: string; refresh_token?: string } = {
            access_token: account.access_token,
          };
          if (account.refresh_token) {
            tokenPayload.refresh_token = account.refresh_token;
          }
          await fetch(`${meetingApiUrl}/internal/platform/teams-token`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(tokenPayload),
          });
        } catch (err) {
          // eslint-disable-next-line no-console
          console.warn(`[terminal-auth] Failed to store Teams token: ${err}`);
          // Don't fail sign-in if token storage fails (enrichment is best-effort)
        }
      }

      return true;
    },
    // Land back on the workbench, HONORING a same-origin callbackUrl so an invite link's ?invite=<token>
    // survives the OAuth round-trip (InviteRedeemer then redeems it post-auth). Off-origin URLs → baseUrl.
    async redirect({ url, baseUrl }) {
      if (url.startsWith("/")) return `${baseUrl}${url}`;
      if (url.startsWith(baseUrl)) return url;
      return baseUrl;
    },
  },
};
