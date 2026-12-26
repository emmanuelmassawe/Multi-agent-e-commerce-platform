import type { NextRequest } from "next/server";

/**
 * Check a browser Origin against the request Host, not Next's bind address.
 * `next start` can bind 0.0.0.0 while the public Host remains the demo IP.
 */
export function isSameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  const host = request.headers.get("host") ?? request.nextUrl.host;
  try {
    const originUrl = new URL(origin);
    const requestUrl = new URL(`${originUrl.protocol}//${host}`);
    return originUrl.host.toLowerCase() === requestUrl.host.toLowerCase();
  } catch {
    return false;
  }
}
