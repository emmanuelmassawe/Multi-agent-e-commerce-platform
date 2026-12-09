# 0033. Live hosting under the account budget

- Status: proposed
- Date: 2026-12-09

## Context

The owner asked to turn on the API and dashboard after the idle AWS foundation was applied. The current account-wide planning target is USD 20 per month before credits. ADR 0024 selects ECS Fargate for stateless services; the architecture calls for a public HTTPS edge with an ALB and private workloads. ADR 0031 leaves dev without NAT, app routes or paid interface endpoints, so the existing private subnets cannot run the intended application services yet.

## Decision drivers

Make the API and dashboard genuinely reachable and healthy, preserve tenant and data security, avoid an unreviewed monthly bill, and keep a reproducible cost review before creating chargeable resources.

## Options considered

1. Deploy the full platform using the existing ECS Fargate and ALB direction. This needs private image pulls, logs, secrets, persistent PostgreSQL, Redis, RabbitMQ and Qdrant, plus a public TLS edge. It requires a complete Terraform plan, image build and push, migrations, backups and a costed account total.
2. Keep the USD 20 target and design a reduced portfolio demonstration with a separate ADR for any stack or security departures. It must clearly state which features are unavailable and must never masquerade as the full multi-tenant production platform.
3. Continue with the already applied idle foundation until a live option has a reviewed cost and operational plan.

## Evidence

The Infracost 2.22.1 ALB-only pricing spike in [cost evidence](../costs.md#live-hosting-alb-cost-floor--2026-12-09) returned USD 17.4762 per month for one public Application Load Balancer in `eu-north-1`, before load balancer capacity units or other services. Together with the previously reviewed USD 4.693 idle-foundation scenario, the priced subtotal is USD 22.1692 per month. This already exceeds the owner's USD 20 target. A [broader cost-only model](../cost-scenarios/full-platform-model.md) returned USD 261.93035 for selected always-on live components, making a combined priced subtotal of USD 266.62335 with the idle foundation. It omits usage and several required resources, so a complete live-platform estimate has **not been measured yet**. Docker CLI is installed outside `PATH`, but its daemon was not running during this review; image build and smoke testing have not run.

## Decision

The owner selected a full-platform cost proposal over a reduced demo and will decide the budget after seeing the evidence. Keep this ADR proposed until the owner sets an account target and the actual deployable Terraform plan has a complete cost and security review. Retain the idle foundation and do not create continuously running services meanwhile. Any change to the stack, public edge or private-subnet rule requires a separately accepted ADR and updated diagrams before implementation.

## Consequences

The applied ECS cluster has no running tasks and there is no public API or dashboard URL. A future live deployment must include an account-wide Infracost review with usage assumptions, Terraform plan, security and migration checks, image build, actual endpoint smoke tests and a rollback path. AWS Budgets notifications alone cannot enforce the monthly target.
