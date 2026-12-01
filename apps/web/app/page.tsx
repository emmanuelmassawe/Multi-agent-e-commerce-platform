"use client";

import { useCallback, useEffect, useState } from "react";

type Profile = { tenant_id: string; email: string; role: string };
type Page<T> = { items: T[]; next_cursor: string | null };
type Overview = { active_runs: number; pending_approvals: number; open_shipments: number; delayed_shipments: number; stockouts: number };
type Approval = { approval_id: string; run_id: string; action: string; status: string; context: Record<string, unknown>; expires_at: string };
type Shipment = { shipment_id: string; order_reference: string | null; carrier: string | null; tracking_number: string | null; status: string; promised_at: string | null; delayed: boolean };
type Alert = { inventory_item_id: string; product_name: string; sku: string; warehouse: string; quantity: number; reserved_quantity: number; available_quantity: number };
type Price = { approval_id: string; run_id: string; action: string; status: string; created_at: string };
type Conversation = { conversation_id: string; customer_name: string; status: string; updated_at: string };
type Message = { message_id: string; direction: string; body: string; created_at: string };
type Settings = { kill_switch_active: boolean; global_stop_active: boolean; can_manage_global_stop: boolean; autonomy: Record<string, string>; run_budget: { max_tokens: number; max_steps: number; max_tool_calls: number; max_wall_seconds: number }; price_rule_count: number; integrations: Record<string, boolean | number | null> };
type Tab = "overview" | "shipments" | "inventory" | "pricing" | "approvals" | "runs" | "conversations" | "settings";
const tabs: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" }, { id: "shipments", label: "Shipments" },
  { id: "inventory", label: "Inventory" }, { id: "pricing", label: "Pricing" },
  { id: "approvals", label: "Approvals" }, { id: "runs", label: "Run trace" },
  { id: "conversations", label: "Conversations" }, { id: "settings", label: "Settings" },
];

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/backend/${path}`, { cache: "no-store", ...init });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}
const when = (value: string | null) => value ? new Date(value).toLocaleString() : "—";
function Empty({ children }: { children: React.ReactNode }) { return <p className="empty">{children}</p>; }

export default function Home() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [ready, setReady] = useState(false);
  const [tab, setTab] = useState<Tab>("overview");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [prices, setPrices] = useState<Price[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [tenantSettings, setTenantSettings] = useState<Settings | null>(null);
  const [runId, setRunId] = useState("");
  const [message, setMessage] = useState("");
  const [runStatus, setRunStatus] = useState("");
  const [events, setEvents] = useState<string[]>([]);

  const load = useCallback(async () => {
    const results = await Promise.allSettled([
      api<Overview>("dashboard/overview"), api<Page<Approval>>("approvals?status=pending"),
      api<Page<Shipment>>("shipments"), api<Page<Alert>>("inventory/alerts"),
      api<Page<Price>>("pricing/recommendations"), api<Page<Conversation>>("conversations"),
      api<Settings>("settings"),
    ] as const);
    if (results[0].status === "fulfilled") setOverview(results[0].value);
    if (results[1].status === "fulfilled") setApprovals(results[1].value.items);
    if (results[2].status === "fulfilled") setShipments(results[2].value.items);
    if (results[3].status === "fulfilled") setAlerts(results[3].value.items);
    if (results[4].status === "fulfilled") setPrices(results[4].value.items);
    if (results[5].status === "fulfilled") setConversations(results[5].value.items);
    if (results[6].status === "fulfilled") setTenantSettings(results[6].value);
    const failed = results.find((result) => result.status === "rejected");
    if (failed?.status === "rejected") setError(String(failed.reason));
    else setError("");
  }, []);

  useEffect(() => {
    api<Profile>("auth/me").then((user) => { setProfile(user); void load(); })
      .catch(() => setProfile(null)).finally(() => setReady(true));
  }, [load]);
  useEffect(() => {
    if (!profile) return;
    const timer = window.setInterval(() => void load(), 15000);
    return () => window.clearInterval(timer);
  }, [profile, load]);
  useEffect(() => {
    if (!runId || !profile) return;
    const controller = new AbortController();
    setEvents([]);
    void (async () => {
      try {
        const response = await fetch(`/api/backend/runs/${runId}/events`, { signal: controller.signal });
        if (!response.ok || !response.body) throw new Error(`Trace unavailable (${response.status})`);
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let pending = "";
        for (;;) {
          const chunk = await reader.read();
          if (chunk.done) break;
          pending += decoder.decode(chunk.value, { stream: true });
          const frames = pending.split("\n\n");
          pending = frames.pop() ?? "";
          for (const frame of frames) {
            const payload = frame.split("\n").find((line) => line.startsWith("data: "));
            if (!payload) continue;
            const parsed = JSON.parse(payload.slice(6)) as { event_type?: string; data?: unknown };
            setEvents((current) => [...current.slice(-99), `${parsed.event_type ?? "event"}: ${JSON.stringify(parsed.data ?? {})}`]);
          }
        }
        const run = await api<{ status: string }>(`runs/${runId}`);
        setRunStatus(run.status);
      } catch (cause) { if (!controller.signal.aborted) setError(String(cause)); }
    })();
    return () => controller.abort();
  }, [runId, profile]);
  useEffect(() => {
    if (!conversationId || !profile) return;
    api<Page<Message>>(`conversations/${conversationId}/messages`)
      .then((result) => setMessages(result.items))
      .catch((cause) => setError(String(cause)));
  }, [conversationId, profile]);

  async function login(form: FormData) {
    setBusy(true); setError("");
    try {
      const response = await fetch("/api/session", { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ tenant_slug: form.get("tenant_slug"), email: form.get("email"), password: form.get("password") }) });
      if (!response.ok) throw new Error("Sign in failed. Check your tenant, email and password.");
      setProfile(await api<Profile>("auth/me"));
      await load();
    } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
  }
  async function logout() {
    await fetch("/api/session", { method: "DELETE" });
    setProfile(null); setRunId(""); setEvents([]);
  }
  async function decide(item: Approval, choice: "approve" | "reject" | "edit") {
    if (!window.confirm(`${choice === "reject" ? "Reject" : "Approve"} ${item.action}?`)) return;
    let body: string | undefined;
    if (choice === "edit") {
      const input = window.prompt("Edit tool input JSON", JSON.stringify(item.context.tool_input ?? {}, null, 2));
      if (input === null) return;
      try { body = JSON.stringify({ tool_input: JSON.parse(input) }); }
      catch { setError("Tool input must be valid JSON."); return; }
    }
    setBusy(true);
    try {
      await api(`approvals/${item.approval_id}${choice === "edit" ? "" : `/${choice}`}`,
        { method: choice === "edit" ? "PATCH" : "POST", body });
      await load();
    } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
  }
  async function startRun() {
    if (!message.trim()) return;
    setBusy(true);
    try {
      const receipt = await api<{ run_id: string }>("runs", { method: "POST", body: JSON.stringify({ message: message.trim() }) });
      setRunId(receipt.run_id); setRunStatus("queued"); setMessage(""); setTab("runs");
    } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
  }
  async function stopTenant(enabled: boolean) {
    if (!window.confirm(enabled ? "Stop all agent runs and scheduled work for this tenant?" : "Resume agent runs and scheduled work for this tenant?")) return;
    setBusy(true);
    try {
      setTenantSettings(await api<Settings>("settings/kill-switch", { method: "POST", body: JSON.stringify({ enabled }) }));
      await load();
    } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
  }
  async function stopGlobal(enabled: boolean) {
    if (!window.confirm(enabled ? "Stop all tenants and scheduled work globally?" : "Resume global operations?")) return;
    setBusy(true);
    try {
      setTenantSettings(await api<Settings>("settings/global-kill-switch", { method: "POST", body: JSON.stringify({ enabled }) }));
      await load();
    } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
  }
  async function setAutonomy(agent_name: string, mode: string) {
    if (!window.confirm(`Set ${agent_name} autonomy to ${mode}?`)) return;
    setBusy(true);
    try {
      setTenantSettings(await api<Settings>("settings/autonomy-changes", { method: "POST", body: JSON.stringify({ agent_name, mode }) }));
      await load();
    } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
  }

  if (!ready) return <main className="center">Loading CLOS…</main>;
  if (!profile) return <main className="login-shell"><div className="login-brand"><span className="brand-mark">C</span><strong>CLOS</strong><p>Commerce and logistics, in one place.</p></div>
    <form className="login-card" onSubmit={(event) => { event.preventDefault(); void login(new FormData(event.currentTarget)); }}>
      <p className="eyebrow">MERCHANT ACCESS</p><h1>Welcome back</h1><p className="muted">Sign in to your tenant workspace.</p>
      <label>Tenant slug<input name="tenant_slug" autoComplete="organization" required /></label>
      <label>Email<input name="email" type="email" autoComplete="username" required /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" minLength={12} required /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form></main>;

  const canApprove = ["owner", "manager", "agent-operator"].includes(profile.role);
  return <div className="app-shell"><aside className="sidebar">
    <div className="wordmark"><span className="brand-mark">C</span><div><strong>CLOS</strong><small>OPERATIONS</small></div></div>
    <div className="workspace-label">WORKSPACE</div><div className="tenant-name" title={profile.tenant_id}>{profile.tenant_id.slice(0, 8)}…</div>
    <nav aria-label="Main navigation">{tabs.map((item) => <button key={item.id} className={tab === item.id ? "nav-item active" : "nav-item"} onClick={() => setTab(item.id)}>{item.label}{item.id === "approvals" && approvals.length > 0 && <span className="badge">{approvals.length}</span>}</button>)}</nav>
    <div className="sidebar-bottom"><span>{profile.email}</span><small>{profile.role}</small><button onClick={() => void logout()}>Switch tenant / sign out</button></div>
  </aside><main className="content">
    <header className="topbar"><div><p className="eyebrow">MERCHANT WORKSPACE</p><h1>{tabs.find((item) => item.id === tab)?.label}</h1></div><button className="secondary" onClick={() => void load()}>Refresh data</button></header>
    {error && <p role="alert" className="error banner">{error}</p>}
    {tab === "overview" && <><div className="hero"><div><p className="eyebrow">TODAY AT A GLANCE</p><h2>Keep every decision in view.</h2><p>Live operational counts from your tenant workspace.</p></div><button className="light-button" onClick={() => setTab("approvals")}>Review approvals</button></div>
      <div className="metrics-grid">{[["Active runs", overview?.active_runs], ["Pending approvals", overview?.pending_approvals], ["Open shipments", overview?.open_shipments], ["Delayed shipments", overview?.delayed_shipments], ["Stockouts", overview?.stockouts]].map(([label, value]) => <article className="metric-card" key={label}><p>{label}</p><strong>{value ?? "—"}</strong></article>)}</div>
      <div className="two-col"><section className="panel"><div className="panel-head"><h2>Needs your attention</h2><button onClick={() => setTab("approvals")}>View inbox</button></div>{approvals.length ? approvals.slice(0, 4).map((item) => <div className="list-row" key={item.approval_id}><strong>{item.action}</strong><span>Expires {when(item.expires_at)}</span></div>) : <Empty>No pending approvals.</Empty>}</section>
      <section className="panel"><div className="panel-head"><h2>Shipment watch</h2><button onClick={() => setTab("shipments")}>View shipments</button></div>{shipments.filter((item) => item.delayed).slice(0, 4).map((item) => <div className="list-row" key={item.shipment_id}><strong>{item.order_reference ?? item.shipment_id.slice(0, 8)}</strong><span>Promised {when(item.promised_at)}</span></div>)}{!shipments.some((item) => item.delayed) && <Empty>No delayed shipments in this page.</Empty>}</section></div></>}
    {tab === "shipments" && <section className="panel"><p className="section-description">Tracking status and promised delivery for the first 50 shipments. Geographic routes need carrier coordinates.</p><div className="table-wrap"><table><thead><tr><th>Order</th><th>Carrier</th><th>Tracking</th><th>Status</th><th>Promised</th></tr></thead><tbody>{shipments.map((item) => <tr key={item.shipment_id}><td>{item.order_reference ?? item.shipment_id.slice(0, 8)}</td><td>{item.carrier ?? "—"}</td><td>{item.tracking_number ?? "—"}</td><td><span className={item.delayed ? "pill danger" : "pill"}>{item.delayed ? "Delayed" : item.status}</span></td><td>{when(item.promised_at)}</td></tr>)}</tbody></table></div>{!shipments.length && <Empty>No shipments recorded yet.</Empty>}</section>}
    {tab === "inventory" && <section className="panel"><p className="section-description">Positions with no available units. Merchant low-stock thresholds are not configured yet.</p><div className="table-wrap"><table><thead><tr><th>Product</th><th>SKU</th><th>Warehouse</th><th>On hand</th><th>Reserved</th><th>Available</th></tr></thead><tbody>{alerts.map((item) => <tr key={item.inventory_item_id}><td>{item.product_name}</td><td>{item.sku}</td><td>{item.warehouse}</td><td>{item.quantity}</td><td>{item.reserved_quantity}</td><td><span className="pill danger">{item.available_quantity}</span></td></tr>)}</tbody></table></div>{!alerts.length && <Empty>No stockouts in this page.</Empty>}</section>}
    {tab === "pricing" && <section className="panel"><p className="section-description">Recorded price proposals. Price changes require the approval workflow.</p><div className="table-wrap"><table><thead><tr><th>Action</th><th>Run</th><th>Status</th><th>Created</th></tr></thead><tbody>{prices.map((item) => <tr key={item.approval_id}><td>{item.action}</td><td><button className="text-button" onClick={() => { setRunId(item.run_id); setTab("runs"); }}>{item.run_id.slice(0, 8)}…</button></td><td><span className="pill">{item.status}</span></td><td>{when(item.created_at)}</td></tr>)}</tbody></table></div>{!prices.length && <Empty>No recorded price proposals.</Empty>}</section>}
    {tab === "approvals" && <section className="panel"><p className="section-description">Review high-risk actions before paused runs resume.</p>{approvals.map((item) => <article className="approval-card" key={item.approval_id}><div><p className="eyebrow">HIGH-RISK ACTION</p><h2>{item.action}</h2><p className="muted">Run {item.run_id} · Expires {when(item.expires_at)}</p><details><summary>Proposed input</summary><pre>{JSON.stringify(item.context.tool_input ?? item.context, null, 2)}</pre></details></div>{canApprove && <div className="actions"><button className="primary" disabled={busy} onClick={() => void decide(item, "approve")}>Approve</button><button className="secondary" disabled={busy} onClick={() => void decide(item, "edit")}>Edit & approve</button><button className="danger-button" disabled={busy} onClick={() => void decide(item, "reject")}>Reject</button></div>}</article>)}{!approvals.length && <Empty>Inbox clear. No pending approvals.</Empty>}</section>}
    {tab === "runs" && <section className="panel"><p className="section-description">Start a supervised run or follow its persisted event stream.</p><div className="run-form"><label>Message<textarea value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Ask about inventory, pricing, logistics or support" /></label><button className="primary" disabled={busy || !message.trim()} onClick={() => void startRun()}>Start run</button></div><div className="trace-head"><label>Run ID<input value={runId} onChange={(event) => setRunId(event.target.value.trim())} placeholder="Paste a run UUID" /></label><span className="pill">{runStatus || "Waiting"}</span></div><div className="trace" aria-live="polite">{events.length ? events.map((event, index) => <p key={index}>{event}</p>) : <Empty>Events appear here when a run is selected.</Empty>}</div></section>}
    {tab === "conversations" && <section className="panel"><p className="section-description">Tenant customer conversations. Select a customer to read the message history.</p><div className="table-wrap"><table><thead><tr><th>Customer</th><th>Status</th><th>Last updated</th></tr></thead><tbody>{conversations.map((item) => <tr key={item.conversation_id}><td><button className="text-button" onClick={() => { setConversationId(item.conversation_id); setMessages([]); }}>{item.customer_name}</button></td><td><span className="pill">{item.status}</span></td><td>{when(item.updated_at)}</td></tr>)}</tbody></table></div>{!conversations.length && <Empty>No conversations recorded yet.</Empty>}{conversationId && <div className="messages"><h2>Conversation history</h2>{messages.length ? messages.map((item) => <article className="message" key={item.message_id}><div><strong>{item.direction}</strong><span>{when(item.created_at)}</span></div><p>{item.body}</p></article>) : <Empty>No messages recorded in this conversation.</Empty>}</div>}</section>}
    {tab === "settings" && <section className="panel"><h2>Workspace settings</h2><div className="setting-row"><div><strong>Current tenant</strong><p>{profile.tenant_id}</p></div><button className="secondary" onClick={() => void logout()}>Switch tenant</button></div><div className="setting-row"><div><strong>Emergency stop</strong><p>Stops new runs and scheduled work. Running graphs cancel at the next node checkpoint.</p>{tenantSettings?.global_stop_active && <p>Global operator stop is active.</p>}</div><button className={tenantSettings?.kill_switch_active ? "secondary" : "danger-button"} disabled={busy || profile.role !== "owner"} onClick={() => void stopTenant(!tenantSettings?.kill_switch_active)}>{tenantSettings?.kill_switch_active ? "Resume tenant" : "Stop tenant"}</button></div>{tenantSettings?.can_manage_global_stop && <div className="setting-row"><div><strong>Global emergency stop</strong><p>Platform operator control for all tenants.</p></div><button className={tenantSettings.global_stop_active ? "secondary" : "danger-button"} disabled={busy} onClick={() => void stopGlobal(!tenantSettings.global_stop_active)}>{tenantSettings.global_stop_active ? "Resume globally" : "Stop globally"}</button></div>}{Object.entries(tenantSettings?.autonomy ?? {}).map(([agent, mode]) => <div className="setting-row" key={agent}><div><strong>{agent} agent</strong><p>Current mode: {mode}</p></div><label>Autonomy mode<select aria-label={`${agent} autonomy mode`} value={mode} disabled={busy || profile.role !== "owner"} onChange={(event) => void setAutonomy(agent, event.target.value)}>{["off", "shadow", "assisted", "autonomous"].map((option) => <option key={option} value={option}>{option}</option>)}</select></label></div>)}</section>}
    {tab === "settings" && tenantSettings && <section className="panel" aria-label="Configuration status">
      <h2>Configuration status</h2>
      <div className="setting-row"><div><strong>Run budget defaults</strong><p>{tenantSettings.run_budget.max_tokens} tokens · {tenantSettings.run_budget.max_steps} steps · {tenantSettings.run_budget.max_tool_calls} tool calls · {tenantSettings.run_budget.max_wall_seconds}s maximum</p></div></div>
      <div className="setting-row"><div><strong>Price rules</strong><p>{tenantSettings.price_rule_count} tenant rules configured</p></div></div>
      <div className="setting-row"><div><strong>Integrations</strong><p>{["shopify", "carrier", "outbound", "price_feed", "tracking_feed"].map((name) => `${name}: ${tenantSettings.integrations[name] ? "configured" : "not configured"}`).join(" · ")}</p><p>Schedule intervals: inventory {tenantSettings.integrations.inventory_interval_seconds ?? "off"}, pricing {tenantSettings.integrations.pricing_interval_seconds ?? "off"}, logistics {tenantSettings.integrations.logistics_interval_seconds ?? "off"} seconds.</p></div></div>
      <p className="muted">Budget, price rule and integration changes use operator configuration.</p>
    </section>}
  </main></div>;
}
