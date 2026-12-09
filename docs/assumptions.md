# Assumptions and unresolved product inputs

## Phase 4

- Read all files under `docs/my-docs/` at phase start on 2026-11-19. Approval approvers, channels,
  and expiration durations are still unspecified. API approval access follows existing RBAC
  `manage_approvals` permission (manager and agent-operator roles); no additional approver role is
  inferred.
- `APPROVAL_EXPIRY_SECONDS` is required before a new `write_high` approval can be requested. No
  default expiration duration is invented. Expired approvals are auto-rejected, audited, and their
  graph resumes with a rejection.
- Dashboard approval notifications stream persisted tenant-scoped audit events over SSE. Email and
  WhatsApp are notification ports with deterministic fakes only; the owner has not selected providers
  or recipients, so no external message is sent.
- `PATCH /v1/approvals/{approval_id}` modifies only the validated tool input and approves that exact
  input. The resumed tool validates it again and verifies the database record before execution.
- Approval API and resume tasks are implemented, but Phase 3 did not wire provider-backed agent
  runners into the worker. Production tool execution therefore still requires those runners to be
  configured; the HITL gate itself fails closed without a requester, interrupt, and persisted verifier.
- PostgreSQL migration 0003 adds a nullable tool idempotency key to existing approval rows. Approval
  context may contain confidential business or personal data and remains classified accordingly in
  the compliance inventory.
- Migration 0003 upgraded, downgraded, and upgraded again on the local PostgreSQL 16 instance.
  Approval, tenant-isolation, tool-idempotency, and checkpoint-recovery PostgreSQL integration tests
  passed on 2026-11-19. CI/local Mermaid rendering remains unavailable because `mmdc` is not installed.
- Approval processing and resume latency are not benchmarked yet. Prometheus exporters and Grafana
  approval panels remain pending; the event stream uses durable audit rows.

## Phase 0

- Read all files under `docs/my-docs/` on 2026-11-18. The folder contains its README and unfilled requirements and business-rules templates; no merchant policies or integration priorities have been supplied.
- Keep the implementation within the stack explicitly prescribed by `AGENTS.md` and `CODEX_MASTER_PROMPT.md`. ADRs 0004 and 0007 were reviewed and accepted for Phase 1; the Phase 1 identity and persistence decision is recorded in ADR 0014.
- Use placeholder local-only credentials in Compose so a developer can start dependencies. Replace them before any shared or deployed environment; no real secrets are included.
- API readiness in the scaffold reports process readiness only. Dependency-aware checks belong with persistence and service wiring in later phases.
- `docker compose config` and YAML parsing succeed. During Phase 1, the PostgreSQL 16 image was pulled and started; PostgreSQL health and tenant RLS were then verified locally.
- No benchmark has been run; performance and cost figures are **not measured yet**.

## Product decisions still needed

Target countries and languages, first commerce/carrier integrations, model providers and budget, approval thresholds, retention periods, and data residency are unspecified. Record those decisions in `docs/my-docs/` before implementing product policies or selecting a cloud region.

## Phase 1

- A user belongs to one tenant. The login form accepts `tenant_slug` only to locate the candidate identity; authorization scope is loaded from the matched user and signed token.
- The API database role is `clos_app`, a non-superuser role. `DATABASE_ADMIN_URL` is reserved for migrations and controlled seeding.
- Local unit tests use SQLite for repository filtering; raw-session RLS verification has passed against local PostgreSQL 16. The older Phase 0 note about image pulls is superseded by this verification.

## Phase 2

- Read all files under `docs/my-docs/` at phase start on 2026-11-18; the requirement and business-rule templates were blank then. A later owner edit specified Gemini free tier and fallback API keys. CLOS now uses a Gemini adapter behind `LLMPort`, with environment-only key rotation. No key value was supplied or stored in the repository.
- Tests use deterministic synthetic responses only; synthetic token/cost records are never represented as real provider measurements. Free-tier requests may be used to improve Google products; direct email, phone-number, and credential-shaped strings are redacted, but this is not full PII detection. Avoid customer-confidential prompts until the privacy controls are reviewed.
- PostgreSQL checkpoint thread IDs are derived as `<tenant_uuid>:<run_uuid>` to scope reads and writes. The checkpointer's internal tables are not tenant-row-RLS tables; app code must only construct checkpoint configs through `checkpoint_config`.
- Supervisor routing and checkpoint resume are implemented and the PostgreSQL recovery test terminates and replaces a worker subprocess. Recovery latency is not measured yet. Business agent actions remain Phase 3; a public run-submission endpoint is not part of this slice.
- The full Compose startup was attempted but could not pull `quay.io/minio/minio:latest` (registry returned HTTP 401); services beyond the already-running PostgreSQL container remain unverified. OpenAPI/AsyncAPI YAML parses, but Spectral, AsyncAPI CLI, and Mermaid rendering were not run locally because Node.js/npm/mmdc are unavailable.

## Phase 3

- Read all files under `docs/my-docs/` at phase start on 2026-11-18. Gemini free tier and fallback API keys are specified, but the business-rules template remains unfilled. There are no thresholds, margin rules, carrier allowlists, delay windows, reorder policies, support languages/tone, or escalation contacts to encode.
- Agent calculations accept tenant rules and operational facts as inputs. Missing thresholds are not inferred: stockout coverage is descriptive, delay detection reports unknown without required timestamps, and price recommendations remain approval-required unless an explicit threshold makes the delta in-rule.
- External commerce, competitor-price, carrier, and support retrieval systems have no selected providers. Phase 3 defines tenant-scoped ports and deterministic fakes. No customer notification is sent; support answers are drafts.
- Write actions remain blocked unless existing tool policy receives a valid persisted approval. The Phase 4 graph interrupt/approval/resume lifecycle is not implemented yet; Phase 3 produces reorder, price, and rebooking proposals without executing them.
- Customer-scoped support retrieval requires `customer_id` in trusted agent context. Tenant and customer scope are not accepted from the query text. Production adapters must enforce those filters.
- Route choice orders supplied options by cost, then duration. No carrier preference or service-level policy was provided. Shipment timestamp comparison requires compatible ISO 8601 UTC timestamps; a configurable delay window remains outstanding.
- Pricing accepts an explicit stockout-risk signal and optional merchant stockout markup. With no configured markup, no price change is inferred from inventory risk; threshold detection remains an input from an inventory policy.
- Agent prompts are versioned. Evals use deterministic synthetic data; no real customer data or real LLM evaluation was used. Agent latency and business outcomes are not measured yet.
- Mermaid source was updated, but local rendering validation remains unavailable because the `mmdc` executable is not installed; CI is configured to render these diagrams.

## Phase 5

The owner's files contain no approved support corpus, embedding provider, residency rule or retention schedule. This phase accepts plain text and uses local lexical features so retrieval sends no personal data to an embedding provider. Only an owner, using a suitably scoped credential, can manage customer memory. A document without a customer ID is an explicitly shared tenant policy. Real merchant-language quality has not been measured.

## Phase 6 integration settings

The owner templates specify no feed URLs, per-tenant signing credentials, polling intervals or merchant quota targets. Each feed and schedule starts disabled. The generic carrier and polling formats are operator-configured adapters. Shopify currently requires a dedicated signing secret for each tenant. The initial quotas and retry limits are configurable engineering defaults. See the [operator runbook](runbooks/async-delivery.md).

## Phase 7 content policy

The owner's templates do not define approved discounts, refunds or topic exceptions. Free-form benefit claims require merchant review. An authenticated owner can still use the existing typed approval workflow. The initial policy targets common English instruction patterns, restricted topics and direct identifier formats. Locale-specific evaluation and policy calibration need representative merchant examples. Docker analysis runs on an isolated runner host with the pinned image provisioned in advance.

## Phase 8 observability

The owner supplied no production alert thresholds, billing rates or evaluation corpus. Alert windows
are initial operator settings. Evaluation uses synthetic cases and requires every deterministic
case to pass. Provider costs are recorded only when reported. Live Gemini judging is opt-in.

## Phase 9 dashboard

The owner's templates still have no carrier coordinates, low-stock thresholds, cost basis, budget policy or integration credentials. The dashboard shows shipment status in a table, stock positions with zero or fewer available units, and persisted price action approvals. It does not calculate or invent map locations, low-stock thresholds or new prices. Tenant switching requires a fresh login because issued tokens are tenant-scoped and no cross-tenant membership endpoint exists. Budget, business-rule and integration configuration remains operator-managed. The owner-only tenant stop uses the existing Redis pause key and is audited in PostgreSQL. Global stop is exposed only when a dedicated platform operator tenant UUID is configured; no ordinary merchant owner receives this control.

## Phase 10 production hardening

The owner has not supplied production traffic, availability, RPO, RTO, backup retention or scaling targets. Local measurements are recorded as evidence, not merchant SLOs. The 5,000 ms API admission and 500 ms tenant-filtered retrieval p95 limits are provisional synthetic CI regression gates, not merchant promises. PostgreSQL PITR and database failover depend on the Phase 11 infrastructure choice; the local restore drill verifies a logical backup only. Worker scale thresholds remain unassigned until representative queue and database measurements exist.

## Phase 11 AWS foundation

On 2026-12-07, the owner selected the EU as the target market, a one-month retention window for application S3 documents, reports and backups, and a USD 20 monthly AWS spending target to preserve USD 100 in credits for roughly five months. Interpret one month as 30 days for S3 lifecycle configuration and USD 20 as an account-wide planning target before credits. The exact EU countries remain unspecified. S3 current objects become eligible for expiration after 30 days; noncurrent versions after one day, then expired delete markers are removed. S3 lifecycle is asynchronous, so a strict deletion deadline needs a verification and explicit-delete job. The seven-day incomplete multipart cleanup is operational hygiene. This decision does not set RDS, PostgreSQL, Qdrant, Redis, log, or Terraform-state retention. Account CloudTrail data events, notification destinations, IAM grants and restore/erase drills remain required before storing customer data.

All three owner files under `docs/my-docs/` were read on 2026-12-02. The requirements and business-rule files are still templates; they do not specify merchant countries, data residency, traffic, budget, retention, or RPO/RTO. The owner initially approved `af-south-1`, which ADR 0023 records; ADR 0029 later superseded it. No AWS resources are to be applied from this work without approved account setup and a reviewed plan.

The owner subsequently identified **Africa** as the broad geography and initially approved AWS Africa (Cape Town), `af-south-1`, for the infrastructure region. ADR 0023 records that historical decision and is superseded by ADR 0029. Specific merchant/customer countries and country-level legal review are still pending; the region selection alone does not authorize production personal-data processing.

The Phase 11 master prompt mentions Qdrant on a dedicated service with EBS/EFS persistence. [Qdrant's installation requirements](https://qdrant.tech/documentation/operations/installation/) reject network file systems such as EFS/NFS. ADR 0025 interprets the viable self-hosted path as private EC2 with EBS block storage, subject to replication and recovery design; it rejects EFS for Qdrant. This conflict and interpretation must be reviewed before production Qdrant infrastructure is accepted.

The network foundation uses a provisional 365-day retention for VPC flow logs and aborts incomplete state-bucket multipart uploads after seven days. Neither is a merchant data retention policy; the owner must review operational log retention before deployment. Bootstrap state-bucket event notifications and cross-region replication remain unconfigured because no alert destination or second region is approved. Account CloudTrail data events for the state bucket are required before first deployment.

ADR 0032 adds a state-object CloudTrail trail and a separate audit bucket. The trail's current-object 90-day and noncurrent-version 30-day retention periods are provisional operator assumptions; the owner has not set security-log retention or a legal compliance period. Verify actual trail delivery after deployment and revisit retention before customer data is stored.

The ECR module retains the most recent 50 tagged images per repository as a provisional rollback allowance. This is not a measured storage budget or approved release-retention policy; review it after deployment frequency and Infracost output are available.

On 2026-12-09, the owner estimated up to 1 GB of combined documents, reports, backups or Docker-image uploads during the first month of the idle dev foundation. Interpret this as upload volume only. It does not establish monthly stored GB, the allocation to S3 versus ECR, request or transfer counts, or a limit on versions and generated logs. Price these separately before deciding whether the USD 20 account target is met.

Later on 2026-12-09, the owner approved a planning sensitivity case for idle dev with 1 GB each of S3, ECR, CloudWatch logs and data transfer plus 10,000 S3 requests per month. These are scenario inputs, not observed usage or AWS-enforced quotas. The profile applies each bound to individual resources and transfer categories, deliberately overstating the combined limits to test the budget. It does not replace account usage measurement after deployment.

On 2026-12-06, the owner reported that the AWS Free plan account uses `eu-north-1` and explicitly instructed the project to use that region. ADR 0029 supersedes ADR 0023, and Terraform now requires `eu-north-1`. This is an infrastructure planning decision; merchant/customer countries, transfer basis for processing in Sweden, LLM processing location, and account plan service eligibility are not yet established. No Terraform-managed AWS resource has been applied.

The owner created the development Gemini API key entry `clos/dev/gemini-api-key` in AWS Secrets Manager in `eu-north-1`, with tags `project=clos`, `env=dev`, `owner=emma`, and `cost-center=portfolio`. The secret value is not stored in this repository. The owner supplied its ARN in conversation; future deployment wiring must reference the existing secret and must not try to create a duplicate. This manual entry predates Terraform management of Secrets Manager resources and does not imply that the application has access to the value or that production PII can be sent to Gemini.

On 2026-12-09, the owner authorized turning on a live deployment after the idle foundation was applied. Interpret this as authorization to prepare, cost, and deploy a viable reviewed configuration; it does not change the earlier USD 20 monthly account target or authorize an unpriced full platform. The ALB-only cost spike plus the idle planning subtotal exceeds that target before application runtime. ADR 0033 records the unresolved hosting choice. The applied idle resources remain in place, and there is no live API or dashboard service yet.

The owner reports that IAM Identity providers is displayed as requiring a Paid subscription in the current AWS Free plan. GitHub Actions OIDC setup is therefore deferred for this account. CI can continue static Terraform validation without AWS credentials; account-backed planning may use a temporary browser-based AWS CLI session if the account permits it. Do not create long-lived AWS access keys as a workaround or change the account plan without an explicit owner decision informed by the billing and account-management consequences.

On 2026-12-07, the owner authenticated AWS CLI 2.43.3 with browser-based `aws login` and confirmed the intended account via STS. Terraform 1.17.2 bootstrap initialization and validation passed, and the owner supplied an account-backed plan proposing nine additions and no changes or destroys in `eu-north-1`. No plan file was saved and no apply was run. This plan does not establish a cost estimate or verify the environment roots.
