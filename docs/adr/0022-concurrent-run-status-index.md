# 0022. Concurrent index migration for run status reads

- Status: accepted
- Date: 2026-12-02

## Context

The dashboard counts active runs by tenant and status. Existing `agent_runs` indexes cover tenant ID but not the combined predicate. Phase 10 needs a real expand-only migration that can be applied while the API remains available.

## Decision drivers

- Preserve reads and writes during deployment.
- Keep the index tenant-first to match row-level security predicates.
- Support a later rollback without removing business data.

## Options considered

1. Keep only the tenant index. This avoids migration risk but leaves the dashboard predicate without a matching composite index.
2. Create a composite index in a regular migration transaction. This can block writes while PostgreSQL builds the index.
3. Create `(tenant_id, status)` concurrently inside an Alembic autocommit block. This avoids the regular index build's write lock and preserves the existing schema.

## Evidence and review

Code inspection confirms the dashboard queries `agent_runs` by tenant ID and status. No query-plan or production latency improvement is claimed; that is **not measured yet**. PostgreSQL's concurrent index behavior is exercised by the Phase 10 local migration drill while authenticated dashboard requests continue. Review selected option 3 as an additive, reversible change. The operational cost is a longer index build and a possible invalid index after an interrupted migration, which the runbook covers.

## Decision

Add `ix_agent_runs_tenant_status` via `CREATE INDEX CONCURRENTLY`, using Alembic's autocommit block. Drop it concurrently on downgrade. Deploy the migration before application code, and check index validity after completion.

## Consequences

The migration cannot be atomic with other DDL in the same transaction. An interrupted build may leave an invalid index requiring operator cleanup and retry. No tenant data is modified. The index adds write and storage overhead that must be measured on production-sized data before further indexing decisions.
