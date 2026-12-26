import { NextRequest, NextResponse } from "next/server";

import { sessionCookieOptions } from "../../../lib/cookies";
import { isSameOrigin } from "../../../lib/origin";

const apiUrl = process.env.CLOS_API_URL ?? "http://127.0.0.1:8000";

export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Origin mismatch" }, { status: 403 });
  }
  let credentials: unknown;
  try {
    credentials = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid login request" }, { status: 400 });
  }
  const upstream = await fetch(`${apiUrl}/v1/auth/token`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(credentials),
    cache: "no-store",
  });
  if (!upstream.ok) {
    return NextResponse.json({ detail: "Login failed" }, { status: upstream.status });
  }
  const tokens = (await upstream.json()) as { access_token: string; refresh_token: string };
  const response = NextResponse.json({ ok: true });
  response.cookies.set("clos_access", tokens.access_token, {
    ...sessionCookieOptions,
    maxAge: 15 * 60,
  });
  response.cookies.set("clos_refresh", tokens.refresh_token, {
    ...sessionCookieOptions,
    maxAge: 30 * 86400,
  });
  return response;
}

export async function DELETE(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Origin mismatch" }, { status: 403 });
  }
  const response = NextResponse.json({ ok: true });
  // Match the login attributes, including Secure and path, so logout also
  // expires the original cookies in both HTTP demos and HTTPS production.
  response.cookies.set("clos_access", "", {
    ...sessionCookieOptions,
    maxAge: 0,
    expires: new Date(0),
  });
  response.cookies.set("clos_refresh", "", {
    ...sessionCookieOptions,
    maxAge: 0,
    expires: new Date(0),
  });
  return response;
}
