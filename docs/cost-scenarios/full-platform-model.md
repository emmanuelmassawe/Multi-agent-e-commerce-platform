# Full-platform monthly cost floor

`full-platform-model.tf.txt` is a **cost-only** HCL fixture with dummy IDs. Do not rename it inside the repository to `.tf` or run `terraform apply` on it. It models one always-on task each for API, web, worker, Beat, Langfuse and Langfuse worker; a public ALB; one NAT gateway; one interface endpoint each for ECR API, ECR Docker, CloudWatch Logs and Secrets Manager; single-instance RDS PostgreSQL, ElastiCache Redis and Amazon MQ RabbitMQ; and private EC2 instances for Qdrant and ClickHouse with small root volumes.

These instance and task sizes are **planning inputs**, not measured capacity. They assume single-AZ data services, one copy of each task, and shared PostgreSQL and Redis for the application and Langfuse. This is a lower-bound development topology, not a production high-availability plan or a deployable Terraform root. The model omits WAF, DNS, additional S3 and ECR usage, log ingestion, network traffic, backups, monitoring services, LLM usage, separate Langfuse storage and any extra capacity needed after load testing. It also omits full IAM, TLS, secret references, migration tasks and security groups; those are required in a real Terraform design.

To reproduce from PowerShell at the repository root:

```powershell
$d = Join-Path $env:TEMP 'clos-full-platform-model'
New-Item -ItemType Directory -Path $d -Force | Out-Null
Copy-Item docs/cost-scenarios/full-platform-model.tf.txt (Join-Path $d 'main.tf')
& "$env:USERPROFILE\Downloads\infracost\infracost.exe" scan --json --currency USD $d |
  Out-File (Join-Path $d 'report.json') -Encoding utf8
```

On 2026-12-09, Infracost 2.22.1 returned USD 261.93035 per month for the fixture. The report had 23 resource entries and no critical diagnostics. Six `aws_ecs_task_definition` entries were unsupported with no separately priced runtime; the six `aws_ecs_service` entries carried the Fargate prices. All usage-driven quantities not supplied by the fixture remain unpriced. See [the account cost evidence](../costs.md#full-platform-cost-floor--2026-12-09) for the combined subtotal and limitations.
