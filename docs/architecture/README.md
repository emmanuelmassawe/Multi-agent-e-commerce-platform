# CLOS architecture diagrams

Diagrams are maintained as Mermaid source and rendered in CI (`scripts/validate_mermaid.py` runs Mermaid CLI over every block in this directory; the styled showcase embeds the same diagrams through Mermaid.js).

The system follows hexagonal/clean architecture (`domain` ← `application` ← `adapters`) with a LangGraph supervisor that routes four specialist agents — Inventory, Pricing, Logistics, Support — behind typed, risk-rated tools, PostgreSQL row-level-security multi-tenancy, and human approval interrupts for high-risk writes.

## Diagram index

| # | Diagram | File | What it shows |
|---|---|---|---|
| 01 | C4 context | [01-context.md](01-context.md) | Merchants, customers, stores, carriers, LLM and notification boundaries |
| 02 | C4 containers | [02-containers.md](02-containers.md) | Dashboard, API, workers, graphs, MCP server, PostgreSQL, Qdrant, Redis, RabbitMQ, Langfuse, Prometheus/Grafana, sandbox |
| 03 | Agent components | [03-agent-components.md](03-agent-components.md) | Per-agent runners, typed tools, policies, versioned prompts, guardrails, Phase 2 runtime |
| 04 | Supervisor graph | [04-supervisor-graph.md](04-supervisor-graph.md) | LangGraph state machine: budgets, intent routing, parallel branches, approval interrupt/resume, validation |
| 05 | Sequences | [05-sequences.md](05-sequences.md) | Run lifecycle, HITL approval/resume, shipment-delay cross-agent flow, RAG ingestion/retrieval, outbox sync (10 diagrams) |
| 06 | ERD | [06-erd.md](06-erd.md) | Initial relational schema |
| 07 | Deployment | [07-deployment.md](07-deployment.md) | Local Compose topology and the approved AWS `eu-north-1` target |
| 08 | Trust boundaries | [08-security.md](08-security.md) | STRIDE threat model and active controls |
| 09 | Seven-day demo | [09-seven-day-demo.md](09-seven-day-demo.md) | Single-EC2 demo topology (ADR 0034) and its deploy → auto-stop → destroy lifecycle |

There is also an [08 — live proposal](08-live-proposal.md) draft alongside the security model.

## Styled showcase

Open [`../diagrams/index.html`](../diagrams/index.html) in a browser for eight presentation-ready renderings (Mermaid.js, consistent palette): system context, containers/stack, supervisor orchestration, HITL approval sequence, RAG pipeline, AWS demo topology, seven-day lifecycle gantt and the measured cost comparison. The white cards are sized for screenshots.

## Current AWS deployment state

- **Applied (idle foundation):** S3 state + KMS, CloudTrail audit, USD 20 budget with 80/100% alerts, 3-AZ VPC without NAT/interface endpoints in dev (ADR 0031), ECR, ECS cluster without tasks, private S3 buckets — reviewed scenario USD 4.693/month, observed spend USD 0 (2026-12-01→08).
- **Seven-day demo (ADR 0034):** one EC2 `t3.small` in the public subnet runs a trimmed Compose stack with generated secrets, a reboot-safe day-7 auto-stop and mandatory `terraform destroy`; diagram [09](09-seven-day-demo.md), runbook [`../runbooks/aws-7day-demo.md`](../runbooks/aws-7day-demo.md). Cost not measured yet — Infracost scan required before apply.
- **Live platform:** gated by ADR 0033 at a measured floor of USD 266.62/month; no ECS services, ALB or public URL yet. Evidence: [`../costs.md`](../costs.md).

These diagrams describe the phased target. Phase 2 implements the supervisor graph and PostgreSQL checkpoint recovery; agent business actions arrive in Phase 3. Any change to architecture or flow must update the relevant diagram in the same change.
