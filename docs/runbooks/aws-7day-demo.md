# Seven-day single-EC2 demo

Scope: a deliberately small, time-boxed live demo of CLOS in account `151620905426`, region `eu-north-1`, under [ADR 0034](../adr/0034-seven-day-single-ec2-demo.md). One EC2 instance in the applied dev public subnet runs the Compose stack for at most 14 days (`ttl_days` default 7) and then stops itself. This is **not** the production architecture: no ALB, TLS, WAF, RDS, ElastiCache, Amazon MQ, NAT, interface endpoints, Langfuse or Prometheus. Never load real customer data or PII into it.

## What gets created

| Resource | Purpose |
|---|---|
| `aws_instance` (t3.small default, gp3 root volume) | Runs Docker Compose: PostgreSQL 16, Redis, RabbitMQ, Qdrant, API, worker, Beat, Next.js dashboard |
| `aws_security_group` + 1–2 ingress rules | Port 80 from anywhere (HTTP dashboard); optional port 22 from one CIDR |
| IAM role + instance profile (2 managed-policy attachments) | ECR image pulls and AWS Session Manager only |
| Inside the instance | 2 GB swap, `clos-demo-autostop` systemd unit, generated `.env` secrets |

State lives in the existing state bucket under `clos/demo/terraform.tfstate`. The root reads the applied dev foundation state for `vpc_id`, `public_subnet_ids` and `ecr_repository_urls`; it provisions no network of its own.

## Prerequisites

1. AWS CLI authenticated to account `151620905426` (`aws sts get-caller-identity`), Docker daemon running, Terraform `1.17.2` available.
2. The applied dev foundation exists (`clos/dev/terraform.tfstate` returns outputs).
3. Optional: Infracost CLI authenticated for the cost review below.

## Deploy (day 0)

1. From the repository root run `.\scripts\deploy_7day_demo.ps1`. It builds the API and web images, pushes immutable tags `demo-<timestamp>` to the existing `clos-dev/api` and `clos-dev/web` ECR repositories, then runs `terraform init`, `plan` and — only after you confirm — `apply` for `infra/terraform/envs/demo`.
2. Or manually: `terraform -chdir=infra/terraform/envs/demo init` with the backend config `-backend-config=bucket=clos-tfstate-151620905426-eu-north-1 -backend-config=key=clos/demo/terraform.tfstate -backend-config=region=eu-north-1`, then `plan`/`apply` with `image_tag` matching a pushed tag.
3. Wait 3–6 minutes for user data: Docker install, secret generation, image pull, migrations, checkpoint schema, seed, health waits. Progress is in `/var/log/clos-demo-user-data.log` and `/var/log/clos-demo-start.log` on the instance.
4. Fetch the generated login (never stored in Terraform state):
   `aws ssm send-command --document-name AWS-RunShellScript --parameters 'commands=["sudo cat /var/lib/clos-demo/demo-credentials.txt"]' --target <instance-id> --region eu-north-1`
   Dashboard: `http://<public-ip>` — tenant `demo-store`, owner `owner@example.com`, generated password.
5. Optional Gemini key: the demo boots with `APP_ENV=local`, so agents answer through the deterministic **FakeLLM** (synthetic but plausible responses — no external calls, no token cost). For real Gemini answers, append `GEMINI_API_KEY=...` to `/opt/clos/.env` on the instance, then `docker compose restart worker beat`; a configured key always wins over `APP_ENV`.

## Cost review before apply (required)

The account-backed demo plan was measured in [cost evidence](../costs.md): **USD 18.276/month** full-month run-rate and approximately **USD 4.21** for the enforced 7-day TTL window. Re-run the gate whenever the plan or its inputs change:

1. `terraform -chdir=infra/terraform/envs/demo show -json <plan> > <temp>/clos-demo.tfplan.json`
2. `infracost scan --json --currency USD <temp>/clos-demo.tfplan.json`
3. Record tool version, date, git SHA, region, exact command and the priced subtotal in [cost evidence](../costs.md), then compare it with the account target. Inputs that drive the estimate: one `t3.small`, one 30 GB gp3 volume, 7 days, HTTP port 80, no NAT/ALB/endpoints. If the estimate is unacceptable, stop and revise `instance_type`, `ttl_days` or `root_volume_gb`.

## Verify

- `terraform -chdir=infra/terraform/envs/demo output` shows `demo_url`, `instance_id` and the Session Manager command.
- From the instance: `docker compose ps` (all services running/healthy), `curl -fsS http://127.0.0.1:8000/health/ready`, `curl -fsSI http://127.0.0.1/`.
- Login at the dashboard URL, open the dashboard, confirm agent runs reach approval/queue states.
- `systemctl status clos-demo-autostop.service` is active; `cat /var/lib/clos-demo/expire.epoch` holds an epoch about `ttl_days` after deploy (the authoritative TTL — Terraform does not own it, so plans stay at `No changes`).

## Capacity probe

For a bounded synthetic dashboard load test, see [AWS dashboard capacity probe](aws-load-test.md). It is read-only by default, respects the demo's quota limits, and does not establish production capacity.

## Teardown (day 7 and earlier)

Two independent guards stop the spend:

1. **Auto-stop (automatic):** at the TTL the systemd unit runs `shutdown -h now`. Compute charges stop; the stopped instance's EBS volume, security group and IAM objects still exist.
2. **Destroy (required):** run `.\scripts\destroy_7day_demo.ps1` (type `destroy-demo` to confirm) or `terraform -chdir=infra/terraform/envs/demo destroy` with the same variables, especially the original `image_tag`. Verify with `terraform state list` (empty) and the console (no `clos-demo-7day` resources).

ECR images tagged `demo-*` remain; they are covered by the existing lifecycle policy. Delete or keep them at will.

## Emergency stop

If anything misbehaves: `aws ec2 stop-instances --instance-ids <id> --region eu-north-1` stops all charges immediately (state survives), or terminate after `terraform state rm` is not needed — prefer stop, then run the destroy script.

## Security notes

- HTTP only, no TLS: acceptable for a bounded demo with a random JWT secret; do not reuse the URL beyond the TTL.
- The generated `.env` sets `COOKIE_SECURE=false` so the web session cookies work over plain HTTP — browsers reject `Secure` cookies from a public `http://` origin, which would otherwise make login loop. Production deployments must leave `COOKIE_SECURE` unset (Secure remains the default).
- Secrets are generated on the instance at first boot and never enter Terraform state or git.
- SSH is off unless `ssh_ingress_cidr` is set; prefer Session Manager.
- No PII, no real customer data, no production integrations (`INTEGRATIONS={}`).
- The security group intentionally allows world-wide port 80 with a documented checkov skip (ADR 0034); the reviewed live plan must replace it with WAF + TLS + ALB.
