# 0037. Read-only MCP server for operational reads

- Status: accepted
- Date: 2026-12-09

## Context

External AI clients (Claude Desktop, MCP inspectors, agent hosts) increasingly
expect tools through the Model Context Protocol instead of bespoke REST calls.
CLOS already publishes its operational reads as tenant-scoped REST endpoints
(dashboard overview, shipments, inventory alerts, price recommendations, run
status) and exposes customer memory retrieval behind a port. Before the
deployment phase begins, the platform needs an MCP surface that reuses those
reads without duplicating query logic or opening a second write path.

## Decision drivers

- One source of truth: MCP answers must come from the same read models the
  HTTP routes use, so the two surfaces cannot drift.
- Read-only by construction: no approval, run-admission, or mutation tools in
  v1 — writes keep their REST contract and its authz checks.
- Tenant isolation must not depend on the transport: PostgreSQL RLS already
  keys off `app.current_tenant_id`, which `tenant_session` sets for every
  query, and identifiers are validated as UUIDs before a session opens.
- Deployment work is explicitly deferred: v1 should need no network listener,
  no certificates, and no new service.
- Keep the dependency honest: `mcp` is a normal PyPI library pinned like the
  rest of the stack.

## Options considered

1. MCP *client* inside the agent runtime (CLOS calls out to external MCP
   servers) — rejected for now: it adds an outbound dependency to the agent
   hot path and does not give desktop clients access to CLOS data; revisit
   when integrations need third-party tools.
2. Streamable-HTTP MCP server with bearer/OIDC auth — deferred to the
   deployment phase: it requires the TLS termination and identity story that
   the deployment work will settle; nothing in the read model changes when it
   arrives.
3. Read-only stdio server reusing `clos.apps.read_models` (chosen): zero
   network surface (the client spawns the process), identical query code, and
   a tool surface small enough to pin with unit tests.

## Decision

Add `clos.apps.mcp_server`, a stdio MCP server (`python -m
clos.apps.mcp_server`) built on the `mcp` SDK's `MCPServer`, exposing six
read-only tools that mirror the REST reads:

| Tool | Mirrors |
|---|---|
| `dashboard_overview` | `GET /v1/dashboard/overview` |
| `list_shipments` | `GET /v1/shipments` |
| `list_inventory_alerts` | `GET /v1/inventory/alerts` |
| `list_price_recommendations` | `GET /v1/pricing/recommendations` |
| `get_run_status` | `GET /v1/runs/{run_id}` |
| `search_customer_memory` | memory retrieval (plain repository search) |

The shared query functions live in `clos.apps.read_models`; the FastAPI
routes became thin adapters over them. Every tool takes an explicit
`tenant_id` (plus resource ids) as strings, parses them as UUIDs before any
configuration or connection is touched, and runs inside `tenant_session` so
RLS applies unchanged. Unit tests pin the published tool names and
descriptions and the validation order.

## Consequences

- `mcp>=2,<3` joins the runtime dependencies; the lock and
  `requirements.lock.txt` carry it.
- The stdio transport trusts whoever spawns the process (local machine or
  container entrypoint); remote exposure waits for the deployment phase,
  which will add an HTTP transport and auth in a follow-up ADR.
- Read-model changes now affect two surfaces at once — the route contract
  tests and the MCP tool-surface test keep both honest.
- Writes, approvals, and run admission remain REST-only, so the MCP surface
  cannot bypass role checks or HITL gates.
