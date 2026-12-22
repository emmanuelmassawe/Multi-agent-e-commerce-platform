# 0034. Seven-day single-EC2 demo under the budget gate

- Status: accepted
- Date: 2026-12-09

## Context

The owner wants a live, reachable CLOS demo on AWS for seven days and then wants it removed, using as few resources as possible. ADR 0033 holds the live-hosting budget gate: the reviewed full-platform cost floor is USD 266.62335 per month and the account target is USD 20 per month, so no continuously running application service has been deployed. The idle dev foundation (VPC, ECR, ECS cluster without tasks, S3, KMS, CloudTrail, Budgets) is applied in account `151620905426`, region `eu-north-1`. ADR 0033 explicitly allows a reduced demo to proceed once its cost is planned and the owner chooses it.

## Decision drivers

Stay far below any monthly commitment, keep the demo disposable and self-terminating, reuse the applied foundation instead of provisioning new networking, avoid paid edge and data services, keep secrets out of state and git, and preserve a reproducible cost review before any chargeable resource exists.

## Options considered

1. Full Fargate + ALB platform (ADR 0024 direction). Measured cost floor USD 266.62335 per month with NAT, endpoints and data services; needs ADR 0025/0027/0028 decisions first. Rejected: over the target and not deletable in seven days.
2. ALB-only live edge. Measured floor USD 22.1692 per month with the idle foundation, already above the USD 20 target before any task runs. Rejected.
3. Single EC2 instance in the applied dev public subnet running the existing Docker Compose stack, with an in-instance TTL auto-stop at day 7 and `terraform destroy` as the required cleanup. No ALB, NAT, endpoints, RDS, ElastiCache, Amazon MQ, Langfuse or Prometheus.

## Evidence

Measured figures from [cost evidence](../costs.md): idle foundation USD 4.693 per month applied; ALB floor USD 17.4762 per month; full-platform floor USD 266.62335 per month; actual account spend USD 0 for 2026-12-01 to 2026-12-08. The single-EC2 demo plan cost is **not measured yet**; the runbook requires an Infracost scan of the demo plan before apply and records the result in `docs/costs.md`. The demo stack reuses the Compose services proven by the local runbooks (health checks, migrations, checkpoint setup, seed) with Langfuse, ClickHouse, MinIO, Prometheus and Grafana removed.

## Decision

Accept option 3. Create the Terraform root `infra/terraform/envs/demo` with a bounded scope: one EC2 instance (default `t3.small`, `ttl_days` 7, maximum 14, gp3 root volume 20–100 GB), one security group (port 80 world-wide for HTTP, optional port 22 from a single CIDR), and an instance role limited to ECR reads plus Session Manager. The root reads the applied dev state for network and ECR outputs and writes its own state to `clos/demo/terraform.tfstate`. User data generates all secrets on the instance, writes `/opt/clos/.env`, starts the trimmed Compose stack from immutable `demo-*` ECR tags, and schedules `clos-demo-autostop.service`, which halts the instance at the TTL. Cleanup requires `scripts/destroy_7day_demo.ps1` after the auto-stop. The demo must never be described as the production platform: it has no TLS, no private-subnet workloads, no HA and no real-data permission.

## Consequences

A reachable demo URL exists for at most 14 days, then compute stops on its own; EBS, security group and IAM objects remain until `terraform destroy`. The security group's world-wide HTTP rule carries documented checkov skips. The stack omits observability (Langfuse, Prometheus, Grafana), so agent tracing and dashboards are unavailable in the demo; without a Gemini key the demo runs the deterministic FakeLLM under `APP_ENV=local`, and a supplied key always takes precedence. The applied foundation remains untouched apart from reading its state. Any move from this demo to a live service re-opens ADR 0033 with a complete, deployable Infracost report. Diagrams: [09 — seven-day demo](../architecture/09-seven-day-demo.md).
