import { NextRequest, NextResponse } from "next/server";

const apiUrl = process.env.CLOS_API_URL ?? "http://127.0.0.1:8000";
const readable = [
  /^auth\/me$/,
  /^dashboard\/overview$/,
  /^shipments$/,
  /^inventory\/alerts$/,
  /^pricing\/recommendations$/,
  /^conversations$/,
  /^approvals$/,
  /^runs\/[0-9a-f-]{36}$/i,
  /^runs\/[0-9a-f-]{36}\/events$/i,
  /^approvals\/events$/,
];
const writable = [
  /^runs$/,
  /^approvals\/[0-9a-f-]{36}\/(approve|reject)$/i,
  /^approvals\/[0-9a-f-]{36}$/i,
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
  const access = request.cookies.get("clos_access")?.value;
  if (!access) return NextResponse.json({ detail: "Login required" }, { status: 401 });
  const url = `${apiUrl}/v1/${route}${request.nextUrl.search}`;
  const headers = new Headers({ authorization: `Bearer ${access}` });
  if (method !== "GET") {
    headers.set("content-type", "application/json");
    headers.set("Idempotency-Key", request.headers.get("Idempotency-Key") ?? crypto.randomUUID());
  }
  const upstream = await fetch(url, {
    method,
    headers,
    body: method === "GET" ? undefined : await request.text(),
    cache: "no-store",
  });
  const response = new NextResponse(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/json",
      "cache-control": "no-store",
      ...(route.endsWith("/events") ? { "x-accel-buffering": "no" } : {}),
    },
  });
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
