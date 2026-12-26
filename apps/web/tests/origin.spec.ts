import { expect, test } from "@playwright/test";
import { NextRequest } from "next/server";

import { isSameOrigin } from "../lib/origin";

function request(origin: string, host = "public.example"): NextRequest {
  return new NextRequest("http://0.0.0.0:3101/api/session", {
    headers: { origin, host },
  });
}

test("uses the public Host instead of the Next bind address", () => {
  expect(isSameOrigin(request("http://public.example"))).toBe(true);
});

test("normalizes a default port in the Host header", () => {
  expect(isSameOrigin(request("http://public.example", "public.example:80"))).toBe(true);
});

test("rejects cross-origin and malformed Origin headers", () => {
  expect(isSameOrigin(request("https://evil.example"))).toBe(false);
  expect(isSameOrigin(request("not a URL"))).toBe(false);
});

test("keeps non-browser requests without Origin allowed", () => {
  const req = new NextRequest("http://0.0.0.0:3101/api/session", {
    headers: { host: "public.example" },
  });
  expect(isSameOrigin(req)).toBe(true);
});
