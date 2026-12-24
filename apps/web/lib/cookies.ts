/**
 * Session cookie attributes shared by the login and token-rotation routes.
 *
 * `COOKIE_SECURE=false` exists for the HTTP-only seven-day demo (ADR 0034):
 * browsers refuse Secure cookies from plain-HTTP public origins, which would
 * make login loop forever. Production deployments leave the variable unset and
 * keep the default Secure behaviour.
 */
export const sessionCookieOptions = {
  httpOnly: true,
  sameSite: "strict" as const,
  secure: process.env.COOKIE_SECURE
    ? process.env.COOKIE_SECURE === "true"
    : process.env.NODE_ENV === "production",
  path: "/",
};
