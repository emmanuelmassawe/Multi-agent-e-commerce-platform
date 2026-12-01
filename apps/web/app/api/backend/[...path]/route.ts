import { NextRequest, NextResponse } from "next/server";

const apiUrl = process.env.CLOS_API_URL ?? "http://127.0.0.1:8000";
const readable = [
  /^auth\/me$/,
  /^dashboard\/overview$/,
  /^shipments$/,
  /^inventory\/alerts$/,
  /^pricing\/recommendations$/,
  /^conversations$/,
  /^conversations\/[0-9a-f-]{36}\/messages$/i,
  /^settings$/,
  /^approvals$/,
  /^runs\/[0-9a-f-]{36}$/i,
  /^runs\/[0-9a-f-]{36}\/events$/i,
  /^approvals\/events$/,
];
const writable = [
  /^runs$/,
  /^approvals\/[0-9a-f-]{36}\/(approve|reject)$/i,
  /^approvals\/[0-9a-f-]{36}$/i,
  /^settings\/(kill-switch|global-kill-switch|autonomy-changes)$/,
];

async function forward(request: NextRequest, path: string[], method: "GET" | "POST" | "PATCH") {
  const route = path.join("/");
  if (!(method === "GET" ? readable : writable).some((pattern) => pattern.test(route))) {
    return NextResponse.json({ detail: "Unknown dashboard resource" }, { status: 404 });
  }
  const origin = request.headers.get("origin");
  if (method !== "GET" && origin && new URL(origin).host !== request.nextUrl.host) {
    return NextResponse.json({ detail: "Origin mismatch" }, { status: 403 });
  }
  let access = request.cookies.get("clos_access")?.value;
  const refresh = request.cookies.get("clos_refresh")?.value;
  if (!access && !refresh) return NextResponse.json({ detail: "Login required" }, { status: 401 });
  const url = `${apiUrl}/v1/${route}${request.nextUrl.search}`;
  const body = method === "GET" ? undefined : await request.text();
  const key = request.headers.get("Idempotency-Key") ?? crypto.randomUUID();
  const call = (token: string) => {
    const headers = new Headers({ authorization: `Bearer ${token}` });
    if (method !== "GET") {
      headers.set("content-type", "application/json");
      headers.set("Idempotency-Key", key);
    }
    return fetch(url, { method, headers, body, cache: "no-store" });
  };
  let upstream = access ? await call(access) : null;
  let rotated: { access_token: string; refresh_token: string } | null = null;
  if ((!upstream || upstream.status === 401) && refresh) {
    const renewed = await fetch(`${apiUrl}/v1/auth/refresh`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
      cache: "no-store",
    });
    if (renewed.ok) {
      rotated = await renewed.json() as { access_token: string; refresh_token: string };
      access = rotated.access_token;
      upstream = await call(access);
    }
  }
  if (!upstream) return NextResponse.json({ detail: "Login required" }, { status: 401 });
  const response = new NextResponse(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/json",
      "cache-control": "no-store",
      ...(route.endsWith("/events") ? { "x-accel-buffering": "no" } : {}),
    },
  });
  if (rotated) {
    const options = { httpOnly: true, sameSite: "strict" as const, secure: process.env.NODE_ENV === "production", path: "/" };
    response.cookies.set("clos_access", rotated.access_token, { ...options, maxAge: 15 * 60 });
    response.cookies.set("clos_refresh", rotated.refresh_token, { ...options, maxAge: 30 * 86400 });
  }
  return response;
}

type Context = { params: Promise<{ path: string[] }> };

export async function GET(request: NextRequest, context: Context) {
  return forward(request, (await context.params).path, "GET");
}

export async function POST(request: NextRequest, context: Context) {
  return forward(request, (await context.params).path, "POST");
}

export async function PATCH(request: NextRequest, context: Context) {
  return forward(request, (await context.params).path, "PATCH");
}
