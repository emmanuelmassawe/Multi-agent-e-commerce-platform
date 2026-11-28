import { NextRequest, NextResponse } from "next/server";

const apiUrl = process.env.CLOS_API_URL ?? "http://127.0.0.1:8000";
const cookieOptions = {
  httpOnly: true,
  sameSite: "strict" as const,
  secure: process.env.NODE_ENV === "production",
  path: "/",
};

export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin");
  if (origin && new URL(origin).host !== request.nextUrl.host) {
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
  response.cookies.set("clos_access", tokens.access_token, { ...cookieOptions, maxAge: 15 * 60 });
  response.cookies.set("clos_refresh", tokens.refresh_token, { ...cookieOptions, maxAge: 30 * 86400 });
  return response;
}

export async function DELETE(request: NextRequest) {
  const origin = request.headers.get("origin");
  if (origin && new URL(origin).host !== request.nextUrl.host) {
    return NextResponse.json({ detail: "Origin mismatch" }, { status: 403 });
  }
  const response = NextResponse.json({ ok: true });
  response.cookies.delete("clos_access");
  response.cookies.delete("clos_refresh");
  return response;
}
