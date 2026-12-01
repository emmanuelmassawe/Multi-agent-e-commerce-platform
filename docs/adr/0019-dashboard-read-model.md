# 0019. Tenant-scoped dashboard read model

- Status: accepted after technical review on 2026-12-01
- Date: 2026-11-28

## Context

The Phase 9 dashboard needs current operational records. The existing API exposes approvals and individual runs, but has no merchant overview, shipment list, inventory alerts, or price review list.

## Decision drivers

Keep the OpenAPI contract first, enforce tenant RLS, avoid invented metrics, and preserve the existing PostgreSQL source of truth.

## Options considered

- Add small tenant-scoped REST read endpoints over existing PostgreSQL records.
- Query Prometheus and Langfuse directly from the browser.
- Create a new materialized dashboard store.

## Evidence and review

The existing models contain the operational records and the API has a tenant-scoped session helper. Performance and cost comparisons are not measured yet. Direct browser access to observability tools would expose operator-only data. A separate store adds synchronization work without a measured need. No dissent was recorded during the implementation review; merchant feedback is pending.

## Decision

Add resource-oriented, read-only dashboard endpoints. Use the authenticated tenant from the bearer token, explicit tenant filters, PostgreSQL RLS, bounded lists, and empty states. The Next.js server proxies requests and keeps credentials in HTTP-only cookies. A map is deferred until real geographic coordinates exist; shipment tracking uses a table.

## Consequences

The API owns KPI definitions and the browser never reads database or Prometheus credentials. The API supports cursor pagination; the first dashboard view loads one bounded page. Any later source or field change must update the contract and this ADR.

## Verification

The PostgreSQL dashboard integration test creates two tenants and confirms overview counts, price proposals and conversation history remain scoped. The Next.js production build and Playwright approval flow pass. Dashboard performance is not measured yet.
