import { expect, test } from "@playwright/test";
import { NextRequest } from "next/server";

import { DELETE } from "../app/api/session/route";

test("logout expires both cookies with the login attributes", async () => {
  const request = new NextRequest("http://public.example/api/session", {
    method: "DELETE",
    headers: { host: "public.example", origin: "http://public.example" },
  });
  const response = await DELETE(request);
  const cookies = response.headers.getSetCookie();

  expect(response.status).toBe(200);
  expect(cookies).toHaveLength(2);
  for (const cookie of cookies) {
    expect(cookie).toContain("Path=/");
    expect(cookie).toContain("Max-Age=0");
    expect(cookie).toContain("Expires=Thu, 01 Jan 1970");
    expect(cookie).toContain("HttpOnly");
    expect(cookie).toContain("SameSite=strict");
  }
});
