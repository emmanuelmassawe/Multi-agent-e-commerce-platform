# CLOS AWS infrastructure foundation

Phase 11 starts with ADRs [0023-0029](../../docs/adr/index.md), a [state bootstrap](bootstrap/README.md), a [three-AZ network module](modules/network/README.md), [private ECR repositories](modules/ecr/README.md), an [ECS Fargate cluster](modules/ecs-cluster/README.md) and [application S3 buckets](modules/s3/README.md) reused by `envs/dev`, `envs/staging` and `envs/prod`. This is a foundation only: it does not yet create an API endpoint or a production data plane. The owner selected `eu-north-1` in [ADR 0029](../../docs/adr/0029-eu-north-1-region.md); every root requires that region explicitly with no default. Specific merchant countries and production data-processing review remain open. The Qdrant storage conflict is recorded in [ADR 0025](../../docs/adr/0025-qdrant-aws-hosting.md).

## Local validation

Use Terraform 1.17.2 and AWS provider 6.74.0. From the repository root:

Each root commits a provider lock file with checksums for both `windows_amd64` (local development) and `linux_amd64` (GitHub Actions). When changing a provider version, regenerate each root's lock file with `terraform providers lock -platform=windows_amd64 -platform=linux_amd64`, review the signed checksums, and keep CI's `-lockfile=readonly` verification enabled.

```powershell
terraform fmt -check -recursive infra/terraform
terraform -chdir=infra/terraform/envs/dev init -backend=false -input=false
terraform -chdir=infra/terraform/envs/dev validate
terraform -chdir=infra/terraform/envs/staging init -backend=false -input=false
terraform -chdir=infra/terraform/envs/staging validate
terraform -chdir=infra/terraform/envs/prod init -backend=false -input=false
terraform -chdir=infra/terraform/envs/prod validate
terraform -chdir=infra/terraform/bootstrap init -backend=false -input=false
terraform -chdir=infra/terraform/bootstrap validate
```

`init -backend=false` verifies module/provider configuration locally and does not connect to a state bucket. On 2026-12-07, `fmt -check` and `validate` passed for bootstrap, dev, staging and prod. The owner ran an early bootstrap plan against the approved `eu-north-1` account; it proposed nine additions and no changes or destroys, before the budget resource was added. The bootstrap state bucket and KMS key do not exist yet. Environment plans still require remote state, permissions and valid private variables. The owner later authorized applying only bootstrap and idle dev after the [apply runbook](../../docs/runbooks/aws-idle-dev-apply.md) gates pass. Staging and production are outside that authorization.

## Environment plan procedure

Initialize each root with an S3 bucket, region, KMS key ARN and a distinct state key using a private `backend.hcl` file or `-backend-config` arguments. Backend encryption and S3 lockfiles are enabled in code. Supply `TF_VAR_aws_region`, `TF_VAR_owner` and `TF_VAR_cost_center` privately. Run `terraform plan -out=clos.tfplan`, review the human-readable plan and attach a redacted plan summary to the infrastructure PR. Never upload the raw binary plan publicly. A production apply additionally requires manual approval. Values in `terraform.tfvars.example` are placeholders and must not be used for a real plan.

Local modules are pinned to the same repository commit as their roots. Provider and CLI versions are exact. No credentials, state, plans or real customer data belong in git. The planned CI pipeline needs GitHub OIDC roles and scoped permissions before it can produce account-backed plans. The owner's Free plan UI marks IAM Identity providers as requiring Paid, so OIDC integration is deferred; do not substitute long-lived AWS keys. [Cost evidence](../../docs/costs.md) is currently not measured.
