# ADR index

| ADR | Topic | Status |
|---|---|---|
| [0001](0001-record-project-decisions.md) | Decision process and initial stack constraints | proposed |
| [0002](0002-python-fastapi.md) | Python and FastAPI | proposed |
| [0003](0003-langgraph-checkpointing.md) | LangGraph and Postgres checkpoints | accepted |
| [0004](0004-hexagonal-architecture.md) | Hexagonal architecture | proposed |
| [0005](0005-postgres-qdrant-memory.md) | Postgres source of truth and Qdrant index | accepted |
| [0006](0006-celery-rabbitmq.md) | Celery and RabbitMQ | accepted |
| [0007](0007-tenant-isolation-rls.md) | Tenant isolation and RLS | proposed |
| [0008](0008-hitl-approvals.md) | Human approval for high-risk actions | accepted |
| [0009](0009-contract-first-api.md) | Contract-first versioned API | proposed |
| [0010](0010-observability.md) | Langfuse, OTel, Prometheus | proposed |
| [0011](0011-guardrails.md) | Guardrails interface | accepted |
| [0012](0012-sandbox.md) | Sandboxed execution | accepted |
| [0013](0013-llm-port-fallback.md) | LLM port, Gemini adapter, and key fallback | accepted |
| [0014](0014-phase1-identity-and-persistence.md) | Phase 1 identity and persistence model | accepted |
| [0015](0015-agent-runtime-budget-and-tools.md) | Agent runtime budgets and typed tools | accepted |
| [0016](0016-phase3-agent-boundaries.md) | Phase 3 agent boundaries and tenant-scoped ports | accepted |
| [0017](0017-memory-projection.md) | Customer memory projection, scoped retrieval and erasure | accepted |
| [0018](0018-async-delivery.md) | Durable asynchronous delivery and run journal | accepted |
| [0019](0019-dashboard-read-model.md) | Tenant-scoped dashboard read model | accepted |
| [0020](0020-tenant-dashboard-controls.md) | Audited tenant and platform stop controls | accepted |
| [0021](0021-memory-index-outage-response.md) | Memory index outage response | accepted |
| [0022](0022-concurrent-run-status-index.md) | Concurrent migration for run status reads | accepted |
| [0023](0023-aws-region-and-residency.md) | AWS region and data residency | superseded by 0029 |
| [0024](0024-ecs-fargate-compute.md) | ECS Fargate for stateless services | accepted |
| [0025](0025-qdrant-aws-hosting.md) | Qdrant hosting and persistent storage | proposed |
| [0026](0026-managed-rabbitmq.md) | Managed RabbitMQ on AWS | accepted |
| [0027](0027-langfuse-aws-hosting.md) | Langfuse hosting on AWS | proposed |
| [0028](0028-aws-llm-provider.md) | LLM provider for AWS deployment | proposed |
| [0029](0029-eu-north-1-region.md) | AWS Europe (Stockholm) region | accepted |
| [0030](0030-application-s3-retention.md) | Thirty-day application S3 retention | accepted |
| [0031](0031-idle-dev-network-cost.md) | Defer paid dev egress until workloads exist | accepted |
| [0032](0032-state-access-audit.md) | CloudTrail audit of Terraform state object access | accepted |
| [0033](0033-live-hosting-budget-gate.md) | Live hosting under the account budget | proposed |
| [0034](0034-seven-day-single-ec2-demo.md) | Seven-day single-EC2 demo under the budget gate | accepted |
| [0035](0035-login-brute-force-lockout.md) | Login brute-force lockout and per-IP throttle | accepted |
| [0036](0036-hybrid-embedding-and-llm-caching.md) | Hybrid embedding and LLM response caching | accepted |
| [0037](0037-mcp-server.md) | Read-only MCP server for operational reads | accepted |
