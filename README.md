# CLOS
<img width="1366" height="643" alt="image" src="https://github.com/user-attachments/assets/fed342d7-706e-4593-94fe-07b2c7004ddf" />


**Commerce & Logistics Operating System** — a multi-tenant, production-grade multi-agent platform that lets merchants simultaneously track shipments, set competitive prices, manage inventory, and answer customers through AI agents with human-in-the-loop control.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"ui-sans-serif, system-ui, sans-serif","primaryColor":"#dbeafe","primaryTextColor":"#1e3a8a","primaryBorderColor":"#2563eb","lineColor":"#64748b"}}}%%
flowchart LR
  Merchant["Merchant and staff"] -->|operations and approvals| CLOS["CLOS multi-agent platform"]
  Customer["End customer"] -->|support conversations| CLOS
  CLOS <-->|catalog, stock, orders| Store["Shopify / WooCommerce"]
  CLOS <-->|tracking and booking| Carrier["Carriers"]
  CLOS -->|price observations| Competitor["Competitor price sources"]
  CLOS -->|LLM inference with budgets and fallback| LLM["Gemini via LLMPort"]
  CLOS -->|approved notifications| Notify["Email / WhatsApp"]

  classDef sys fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
  classDef actor fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
  classDef ext fill:#f1f5f9,stroke:#94a3b8,stroke-width:1.5px,color:#334155
  class CLOS sys
  class Merchant,Customer actor
  class Store,Carrier,Competitor,LLM,Notify ext
```

## Features

- **Supervisor multi-agent orchestration** — a LangGraph supervisor classifies intent and dispatches four specialist agents in parallel (LangGraph `Send`), then aggregates schema-valid results:
  - **Inventory** — stock monitoring, stockout forecasting, reorder proposals
  - **Pricing** — competitor price comparison and price-change proposals inside merchant rules
  - **Logistics** — shipment tracking, carrier/route planning, delay detection
  - **Customer Support** — tenant-scoped RAG answers and escalation drafts
- **Human-in-the-loop safety** — every `write_high` action (price changes above threshold, purchase orders, bulk messages) pauses the graph via LangGraph `interrupt`, persists an approval + audit event, and resumes only after the exact approved input is revalidated. Global/per-tenant kill switches stop all runs immediately.
- **Cost control as an engineering practice** — per-tenant and per-run token budgets, max graph steps and tool calls, hard stops instead of loops, and Infracost-gated infrastructure changes.
- **Multi-tenancy** — every table carries `tenant_id` with PostgreSQL Row-Level Security; tenant-scoped repositories and vector queries; cross-tenant isolation proven by tests.
- **Durable execution** — LangGraph checkpoints in PostgreSQL (resume after crash), outbox pattern for events, idempotency keys, retries with backoff+jitter, dead-letter queues.
- **Customer memory (RAG)** — Postgres is the source of truth for documents/chunks; Qdrant is a rebuildable derived index synced via the outbox, queried with tenant+customer-scoped **hybrid search** (dense + sparse).
- **Observability** — Langfuse LLM tracing, OpenTelemetry + Prometheus metrics, structlog JSON logs, Grafana dashboards as code.
- **Security** — JWT auth + RBAC, Redis rate limiting with brute-force login lockout, versioned prompts with eval gates, prompt-injection and PII guardrails, sandboxed no-network code execution, secrets only from env/secret manager.

## Architecture

Hexagonal/clean architecture: `domain` (pure) ← `application` (use cases) ← `adapters` (db, http, llm, carriers). Every external system sits behind a Port with a fake implementation for tests.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"ui-sans-serif, system-ui, sans-serif","primaryColor":"#dbeafe","primaryTextColor":"#1e3a8a","primaryBorderColor":"#2563eb","lineColor":"#64748b","secondaryColor":"#ede9fe","tertiaryColor":"#d1fae5"}}}%%
flowchart TB
  Web["Next.js 16 dashboard<br/>approvals inbox, live trace, KPIs"]
  API["FastAPI + Pydantic v2<br/>SSE / WebSocket streaming"]
  Worker["Celery workers + Beat"]
  Graph["LangGraph supervisor + agent graphs<br/>Postgres checkpointer, interrupt approvals"]
  MCP["MCP server (stdio)<br/>read-only tools for AI clients"]
  PG[("PostgreSQL 16<br/>source of truth, RLS, checkpoints")]
  Q[("Qdrant<br/>tenant-scoped hybrid vector index")]
  R[("Redis<br/>cache, quotas, memory")]
  MQ[("RabbitMQ 4")]
  Sand["Isolated Docker sandbox"]

  Web -->|read models, approvals| API
  API --> PG
  API -->|pause controls| R
  API --> MQ
  MQ --> Worker --> Graph
  Graph --> PG
  Graph --> Q
  Graph --> Sand
  MCP -->|same read models, RLS| PG
  MCP --> Q
  MCP --> R

  classDef web fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
  classDef app fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
  classDef data fill:#d1fae5,stroke:#059669,stroke-width:2px,color:#064e3b
  classDef run fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
  class Web web
  class API,Worker,Graph,MCP app
  class PG,Q,R,MQ data
  class Sand run
```

### Agent orchestration

The supervisor graph is the heart of the platform: closed intent routing, parallel specialist fan-out, HITL interrupts for high-risk writes, and hard budget stops at every stage.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"ui-sans-serif, system-ui, sans-serif","primaryColor":"#dbeafe","primaryTextColor":"#1e3a8a","primaryBorderColor":"#2563eb","lineColor":"#64748b","secondaryColor":"#ede9fe","tertiaryColor":"#d1fae5"}}}%%
flowchart TB
  In["POST /v1/runs<br/>202 + run_id"] --> Classify["classify node<br/>input guardrails · budget gate<br/>closed intent routing"]
  Classify -->|"selected agents"| Dispatch["Send() parallel fan-out"]
  Dispatch --> Inv["Inventory<br/>stock, reorder, coverage"]
  Dispatch --> Pri["Pricing<br/>margin floors, markdowns"]
  Dispatch --> Log["Logistics<br/>shipments, delays"]
  Dispatch --> Sup["Support<br/>RAG + evidence screening"]
  Inv --> Agg
  Pri --> Agg
  Log --> Agg
  Sup --> Agg
  Agg["aggregate node<br/>response synthesis"] --> Out["output guardrails<br/>answer validation"]
  Out -->|"live SSE"| Resp["Dashboard<br/>trace, tokens, approvals"]
  Classify -.->|"policy / budget"| Stop["failed · budget_exceeded<br/>+ reason"]
  Dispatch -.->|"write_high tool"| Hitl["HITL interrupt<br/>approve · reject · expire"]
  Hitl -.->|"resume + input revalidation"| Dispatch

  classDef app fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
  classDef run fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
  class Classify,Dispatch,Agg,Out app
  class Stop,Hitl run
```

### Run lifecycle

How one request travels end to end — transactional outbox, tenant-scoped dispatch, per-node Postgres checkpoints, and an SSE journal the dashboard tails:

```mermaid
sequenceDiagram
  actor M as Merchant
  participant API
  participant DB as Postgres (runs + journal)
  participant B as Beat dispatcher
  participant Q as RabbitMQ
  participant W as Worker (LangGraph)
  M->>API: POST /v1/runs (Idempotency-Key)
  API->>DB: run + outbox event (one transaction)
  API-->>M: 202 Accepted + run_id
  B->>DB: find tenants with pending jobs
  B->>Q: dispatch tenant drain
  Q->>W: deliver task
  W->>DB: claim job · checkpoint every node
  W-->>DB: journal events (tools, tokens, status)
  M->>API: GET /v1/runs/{id}/events (SSE)
  API->>DB: read journal after Last-Event-ID
  API-->>M: SSE nodes, tool events, token usage
  Note over W: write_high → interrupt → human approve → resume
```

Full diagram set (C4 context/containers, agent components, supervisor state machine, 10 sequence diagrams, ERD, deployment, threat model, seven-day demo):

- 📖 Index: [`docs/architecture/`](docs/architecture/README.md) — Mermaid source of record, rendered and validated in CI
- 🎨 Styled showcase (8 diagrams, Mermaid.js): open [`docs/diagrams/index.html`](docs/diagrams/index.html) in a browser — LinkedIn-ready white cards

## Caching (hybrid tiers)

| Cache | Tiers | Behaviour |
|---|---|---|
| **Embedding cache** | L1 process LRU (2,048) → L2 Redis (24 h TTL) | Memoises the local hashed embedding for Qdrant upserts and queries; keys are digests of normalised text; Redis outage or corrupt entries fall back to recomputation — it can never block ingestion or retrieval (ADR 0036) |
| **LLM response cache** | Exact SHA-256 prompt replay → feature-space paraphrase match | 600 s TTLs, tenant+task scoping by construction, cosine ≥ 0.97 over the prompt's feature vector, bounded 64-candidate buckets; hits replay original token counts so budgets and usage records stay truthful; `CachingLLM` is fail-open — any cache error falls through to the provider (ADR 0036) |
| **Session summary cache** | Redis | Customer context summaries keyed by a revision stamp, so edits and deletions invalidate them automatically |

Local/test runs work with caching disabled (`cache=None`); the Celery worker holds one process-wide LLM cache per worker.

## MCP server

`clos.apps.mcp_server` exposes the operational reads to MCP clients (Claude Desktop, inspectors, agent hosts) over **stdio** — the client spawns the process, so v1 opens no port and needs no certificates (ADR 0037):

| Tool | Mirrors |
|---|---|
| `dashboard_overview` | `GET /v1/dashboard/overview` |
| `list_shipments`, `list_inventory_alerts`, `list_price_recommendations` | the matching dashboard list endpoints (cursor pagination included) |
| `get_run_status` | `GET /v1/runs/{run_id}` |
| `search_customer_memory` | semantic search over one customer's memory chunks |

The tools call the **same** `clos.apps.read_models` functions as the FastAPI routes, inside `tenant_session`, so PostgreSQL RLS scopes every query to the `tenant_id` the tool is given; ids are parsed as UUIDs before any connection is attempted. It is read-only by design — writes, approvals, and run admission stay on the REST API. Start it with `python -m clos.apps.mcp_server` (requires `DATABASE_URL`); an HTTP transport with authentication is deferred to the deployment phase.

## API security & abuse protection

The in-app API gateway (FastAPI) applies these controls to every request:

| Control | Behaviour |
|---|---|
| **Authentication** | JWT access tokens (15 min) + rotating refresh tokens (30 days, SHA-256 at rest), Argon2 passwords, HMAC-derived `clos.*` API keys — Bearer token or API key on every protected route |
| **Request quota** | Redis rate limit per tenant (240/min) and per user (60/min) with `RateLimit-*` headers; Redis outage fails closed (503) |
| **Login lockout** | 5 failed logins per tenant+email → `429` + `Retry-After` for 15 min; a verified login clears the counter (ADR 0035) |
| **IP login throttle** | 20 failed logins per client IP per 5 min → `429`; only failures count, so shared offices never throttle each other |
| **Input screening** | Pydantic body/header bounds; prompt-injection and restricted-topic patterns reject requests *before* the model sees them; credentials, emails and phone numbers are redacted from prompts |
| **Output guardrails** | `LocalGuardrails` (guardrails-ai validators, ADR 0011) withhold invalid model output; discount/refund promises become a merchant-review referral |
| **Run budgets** | Every supervisor run is capped at 8,000 tokens / 24 steps / 16 tool calls / 120 s and hard-stops when a limit would be exceeded |
| **HITL approvals** | High-risk actions interrupt the graph until a human approves or rejects them |

Honest limits: the gateway is in-app middleware — there is no external WAF yet (an nginx/AWS WAF layer can be layered on later; ADR 0035 explains why the first control lives in the app) — and guardrails are local pattern/validator based by design (ADR 0011) rather than a second model call.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · Celery · LangGraph + Postgres checkpointer · Guardrails AI · OpenTelemetry · structlog · Google Gemini behind `LLMPort` with fallback |
| Frontend | Next.js 16 · React 19 · TypeScript · Playwright (e2e) |
| Data | PostgreSQL 16 (RLS multi-tenancy) · Qdrant 1.12.4 (hybrid vectors) · Redis 7.4 · RabbitMQ 4.0 |
| Observability | Langfuse (LLM tracing) · Prometheus · Grafana · OTLP |
| Quality | uv · ruff · mypy `--strict` · pytest (≥85% coverage gate on domain+application) · golden-dataset agent evals · Spectral (OpenAPI lint) · pre-commit |
| Infrastructure | Docker Compose · GitHub Actions · Terraform 1.17.2 · Infracost cost gates · AWS `eu-north-1` |

## Repository map

| Path | Purpose |
|---|---|
| `src/clos/` | Application: `domain` · `application` · `adapters` · `agents` (supervisor + 4 specialists) · `apps` (API, worker, MCP server) |
| `apps/web/` | Next.js merchant dashboard |
| `prompts/` | Versioned prompt files (every change needs an eval run) |
| `migrations/` | Alembic schema migrations (7 revisions) |
| `infra/terraform/` | AWS IaC: `bootstrap`, `envs/{dev,staging,prod,demo}`, reusable `modules/` |
| `deploy/demo/` | Trimmed Compose stack + boot scripts for the seven-day AWS demo |
| `docs/architecture/` | Mermaid diagrams (C4, agents, sequences, ERD, deployment, threat model, demo) |
| `docs/diagrams/index.html` | Styled Mermaid.js showcase of the headline diagrams |
| `docs/adr/` | 37 architecture decision records (MADR template) |
| `docs/costs.md` | AWS cost evidence: plans, Infracost scans, observed spend |
| `benchmarks/`, `evals/` | Reproducible benchmark scripts + raw results; agent golden datasets |

## AWS deployment status


<img width="1358" height="724" alt="image" src="https://github.com/user-attachments/assets/fb917039-a499-44bb-aa17-834086f4703a" />
<img width="1364" height="725" alt="image" src="https://github.com/user-attachments/assets/a5058b35-428f-45e2-8d5c-3a6386a47681" />
<img width="1363" height="726" alt="image" src="https://github.com/user-attachments/assets/52fb7607-bbe4-4e7b-9b65-2fd89969b8d7" />
<img width="1366" height="725" alt="image" src="https://github.com/user-attachments/assets/0289e945-9536-4290-9aad-f0aa3e382f3f" />
<img width="1360" height="722" alt="image" src="https://github.com/user-attachments/assets/b45d54e7-3ab9-4142-b201-ea1d80d0bf4f" />






Region **`eu-north-1`** (ADR 0029), account budget target **USD 20/month** with AWS Budgets 80%/100% alerts.

**Applied (idle foundation):** S3 Terraform state with KMS + versioning, CloudTrail state-object audit trail, USD 20 budget, 3-AZ VPC (public/app/isolated data subnets, no NAT in dev per ADR 0031), ECR repositories, ECS Fargate cluster (no tasks), private S3 buckets. Reviewed planning scenario: **USD 4.693/month**; observed account spend **USD 0** for 2026-12-01→08.

**Seven-day demo (ADR 0034):** one `t3.small` EC2 in the applied public subnet runs the trimmed Compose stack with first-boot generated secrets, an in-instance TTL auto-stop at day 7, and `terraform destroy` as the required cleanup — no ALB, NAT, endpoints, RDS, ElastiCache, Amazon MQ or observability services. The account-backed plan is **USD 18.276/month full-month run-rate**, approximately **USD 4.21** for the enforced 7-day TTL window; see the [cost evidence](docs/costs.md) and [runbook](docs/runbooks/aws-7day-demo.md).

**Full platform (planned, gated):** the reproducible cost floor is **USD 266.62/month** before deployment (ALB + NAT + 6 Fargate services + RDS + Redis + Amazon MQ + EC2). Live hosting stays gated by ADR 0033 until a deployable plan passes a complete account-wide cost review.

Details and exact commands: [`docs/costs.md`](docs/costs.md) · [`docs/runbooks/aws-idle-dev-apply.md`](docs/runbooks/aws-idle-dev-apply.md) · [`docs/runbooks/aws-7day-demo.md`](docs/runbooks/aws-7day-demo.md)

## Benchmarks (measured, reproducible)

Raw results with dates, git SHAs and exact commands live in [`docs/benchmarks.md`](docs/benchmarks.md) and `benchmarks/results/`. Headline figures:

| Area | Result |
|---|---|
| Supervisor routing (500 runs, FakeLLM) | 100% success · **p50 4.43 ms · p95 11.66 ms · p99 21.10 ms** |
| Tenant-scoped hybrid retrieval (Qdrant) | **recall@5 = 1.00** at 128 and 1,024 points · hybrid **p95 57–67 ms** @128 · **79 ms** @1,024 (beats dense-only at scale) |
| API admission (Locust, local) | **0 failures** · p95 930 ms → **520 ms** on rerun (CI gate: p95 ≤ 5 s) |
| AWS dashboard capacity (Locust) | **Not measured yet** — [bounded ramp runbook](docs/runbooks/aws-load-test.md) |
| Security evaluation | **13/13** injection/isolation/malformed-output cases passed |
| Golden agent decisions | **8/8** matched reference decisions |
| Resilience drills | Qdrant outage (API stays up), worker SIGKILL restart 5.2 s, online index migration 28/28 reads OK |

Synthetic/fake-LLM figures measure local overhead — they are not production throughput or Gemini latency claims.

## Quality gates

- `uv run ruff check . && uv run ruff format --check . && uv run mypy .` (strict)
- `uv run pytest` with ≥85% coverage on domain + application; `uv run pytest evals/` (golden datasets, injection tests)
- `docker compose up` brings the full stack healthy (`/health/live`, `/health/ready`)
- Contract-first OpenAPI 3.1 in `docs/api/openapi.yaml` with drift tests; Mermaid diagrams render in CI
- Terraform: `fmt`, `validate`, `tflint`, `checkov` on every root (including `envs/demo`); Infracost review before any apply; no cost figures without a recorded scan
- Image security: non-root runtime, digest-pinned bases, CycloneDX SBOMs, critical-vulnerability scan, locked-dependency audit

## Local setup

1. Copy `.env.example` to `.env` for local-only development.
2. Run `uv sync --all-groups`.
3. Start PostgreSQL, apply the Alembic migrations and initialize LangGraph checkpoints as described in the [database runbook](docs/runbooks/local-database.md).
4. Run `docker compose up -d --build --wait`.
5. Check `http://localhost:8000/health/live` and `/health/ready`, then open the [merchant dashboard](docs/runbooks/dashboard.md) at `http://127.0.0.1:3100`.

Run schema migrations with `uv run alembic upgrade head` using `DATABASE_ADMIN_URL`. The API uses the restricted `DATABASE_URL` role. Set `AUTH_JWT_SECRET` to a random secret before enabling auth routes. Create the initial owner only through `uv run python -m clos.adapters.db.seed` with `SEED_TENANT_SLUG`, `SEED_OWNER_EMAIL`, and `SEED_OWNER_PASSWORD` set in the environment.

See [`docs/runbooks/local-database.md`](docs/runbooks/local-database.md) for the local database setup and `CODEX_MASTER_PROMPT.md` for the phased implementation plan. The [customer memory runbook](docs/runbooks/customer-memory.md) covers uploading policies, retrieving customer-scoped evidence, erasing private memory, and rebuilding the Qdrant index.
<img width="1353" height="641" alt="image" src="https://github.com/user-attachments/assets/39c6eb79-cce3-4ccd-87d6-ad41c867a25c" />
<img width="1360" height="644" alt="image" src="https://github.com/user-attachments/assets/28e5396f-2b92-4496-91f2-e98a3a5064e4" />
<img width="1365" height="647" alt="image" src="https://github.com/user-attachments/assets/6ba727ca-430d-496e-9e0c-5feb6d553ab5" />
<img width="1361" height="647" alt="image" src="https://github.com/user-attachments/assets/0c6f55f9-368d-4298-bfc6-3bd4d2e88827" />
<img width="1362" height="646" alt="image" src="https://github.com/user-attachments/assets/b6adc450-f467-4157-9bc4-eea88e4a9701" />
<img width="1352" height="639" alt="image" src="https://github.com/user-attachments/assets/3e41ee30-8145-4c76-a190-e93aab5d852b" />
<img width="1359" height="647" alt="image" src="https://github.com/user-attachments/assets/22eb0b08-f3d3-4f83-8b58-137a6ca320ba" />
<img width="1359" height="650" alt="image" src="https://github.com/user-attachments/assets/f13041cc-f176-4f0e-ab3d-d85338cc2d05" />








