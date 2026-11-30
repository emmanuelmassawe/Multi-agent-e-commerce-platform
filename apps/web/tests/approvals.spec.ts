import { expect, test } from "@playwright/test";

const first = "11111111-1111-4111-8111-111111111111";
const second = "22222222-2222-4222-8222-222222222222";
const run = "33333333-3333-4333-8333-333333333333";
const records = [
  { approval_id: first, run_id: run, action: "apply_price_change", status: "pending", context: { tool_input: { price: 12 } }, expires_at: "2030-01-01T00:00:00Z" },
  { approval_id: second, run_id: run, action: "issue_purchase_order", status: "pending", context: { tool_input: { units: 5 } }, expires_at: "2030-01-01T00:00:00Z" },
];

test("owner approves and rejects pending actions", async ({ page }) => {
  const decisions: string[] = [];
  const pending = [...records];
  let authenticated = false;
  let stopped = false;
  await page.route("**/api/session", async (route) => {
    authenticated = true;
    await route.fulfill({ status: 200, json: { ok: true } });
  });
  await page.route("**/api/backend/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace("/api/backend/", "");
    if (path === "auth/me") return route.fulfill(authenticated
      ? { json: { tenant_id: run, email: "owner@example.test", role: "owner" } }
      : { status: 401, json: { detail: "Login required" } });
    if (path === "approvals") return route.fulfill({ json: { items: pending, next_cursor: null } });
    if (path === "dashboard/overview") return route.fulfill({ json: { active_runs: 1, pending_approvals: pending.length, open_shipments: 0, delayed_shipments: 0, stockouts: 0 } });
    if (path === "settings" || path === "settings/kill-switch") {
      if (path.endsWith("kill-switch")) stopped = (route.request().postDataJSON() as { enabled: boolean }).enabled;
      return route.fulfill({ json: { kill_switch_active: stopped, global_stop_active: false, autonomy: { inventory: "shadow", pricing: "shadow", logistics: "shadow", support: "shadow" } } });
    }
    if (path === "shipments" || path === "inventory/alerts" || path === "pricing/recommendations" || path === "conversations") return route.fulfill({ json: { items: [], next_cursor: null } });
    if (route.request().method() === "POST" && path.startsWith("approvals/")) {
      decisions.push(path);
      pending.splice(pending.findIndex((item) => path.includes(item.approval_id)), 1);
      return route.fulfill({ json: { status: path.endsWith("approve") ? "approved" : "rejected" } });
    }
    return route.fulfill({ status: 404, json: { detail: "Missing fixture" } });
  });
  await page.goto("/");
  await page.getByLabel("Tenant slug").fill("test-shop");
  await page.getByLabel("Email").fill("owner@example.test");
  await page.getByLabel("Password").fill("passphrase-for-tests");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: /Approvals/ }).click();
  await expect(page.getByText("apply_price_change")).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Approve", exact: true }).first().click();
  await expect(page.getByText("apply_price_change")).toHaveCount(0);
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Inbox clear. No pending approvals.")).toBeVisible();
  expect(decisions).toEqual([`approvals/${first}/approve`, `approvals/${second}/reject`]);
  await page.getByRole("button", { name: "Settings" }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Stop tenant" }).click();
  await expect(page.getByRole("button", { name: "Resume tenant" })).toBeVisible();
  expect(stopped).toBe(true);
});
