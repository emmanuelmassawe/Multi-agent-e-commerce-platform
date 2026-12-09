# Full-platform AWS launch plan

Status: planning, 2026-12-09. The `bootstrap` and idle `dev` Terraform roots are applied in account `151620905426`, region `eu-north-1`. No public API or dashboard service is running. The owner chose a full-platform cost proposal and will decide the monthly budget after reviewing it.

## Cost and design gate

The reproducible [cost-only model](../cost-scenarios/full-platform-model.md) plus the reviewed idle baseline has a **USD 266.62335 monthly priced subtotal**. It is a lower bound with several usage and service costs omitted. Do not use it as a Terraform apply authorization or a budget cap. Build a deployable Terraform plan and a complete Infracost report, then compare that report and current account usage with the owner's new pre-credit monthly target. [ADR 0033](../adr/0033-live-hosting-budget-gate.md) stays proposed until this decision is made.

## Dependency order

1. Finalize the Qdrant block-storage and recovery decision (ADR 0025), Langfuse hosting and trace residency (ADR 0027), and LLM processing location and data minimization (ADR 0028). Choose a public DNS name and TLS certificate strategy. Preserve the private workload and isolated data subnet rules.
2. Add documented Terraform modules for private network egress, ALB/WAF/DNS/ACM, RDS PostgreSQL 16 with backups, ElastiCache Redis, Amazon MQ RabbitMQ, Qdrant with encrypted EBS and reindex, Langfuse dependencies if approved, ECS services, IAM roles and Secrets Manager references. Use distinct service security groups, KMS encryption, retention rules, backups, least-privilege policies, and mandatory tags. Produce and review the plan before apply.
3. Build the pinned API and web images, scan them, push immutable digests to the existing ECR repositories, and record the exact digests in Terraform deployment inputs. The Docker CLI is installed on the owner's machine but its daemon was unavailable during this planning review; image build and runtime smoke tests have not run.
4. Deploy data dependencies privately, run PostgreSQL migrations as a one-off task, then deploy API, web, worker and Beat with deployment rollback and zero unsafe default credentials. Start in tenant shadow mode, retain kill-switch controls and high-risk approval interrupts. Enable Qdrant reindex and backup/restore jobs.
5. Verify TLS, public `/health/live` and `/health/ready`, dashboard login, tenant isolation, approval pause/resume, queue delivery, retrieval, observability and rollback. Record a real benchmark and actual AWS spend. Only then call the application live.

No real customer data or PII should enter the AWS workload before the region and Gemini/trace transfer reviews, retention jobs and deletion paths are complete. The current idle foundation can remain for cost-controlled development while the live plan is built.
