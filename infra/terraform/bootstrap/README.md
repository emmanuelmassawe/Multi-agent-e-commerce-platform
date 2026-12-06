# Remote-state bootstrap

This Terraform root creates an S3 state bucket with versioning, object lock, public access block, TLS-only bucket policy and KMS encryption. It uses temporary **local** state only to solve the bootstrap dependency, then must be migrated to the new bucket before any environment plan. Keep the temporary state outside git, encrypt its disk, restrict access, and remove it only after verifying the remote migration and backup. The owner approved `af-south-1` in ADR 0023; bootstrap still requires an approved AWS account and a reviewed plan.

1. In an approved AWS account, provide `aws_region`, `state_bucket_name`, `owner`, and `cost_center` through a private variable file or `TF_VAR_*` environment variables. Never commit values or credentials.
2. Run `terraform init`, `terraform plan -out=bootstrap.tfplan`, review the plan, and apply only after the owner's explicit approval. The Phase 11 prompt forbids this agent from applying real AWS infrastructure.
3. Add an `s3` backend block to this root after the bucket exists, with `use_lockfile = true`, `encrypt = true`, and backend parameters supplied privately; run `terraform init -migrate-state`. Verify remote state and locking before deleting local copies.
4. Initialize each environment with the bucket, a distinct `key` (such as `clos/dev/terraform.tfstate`), the approved region and KMS key ARN as private `-backend-config` values. Do not store backend credentials in source files.

The [S3 backend documentation](https://developer.hashicorp.com/terraform/language/backend/s3) recommends bucket versioning and supports S3 lockfiles. Bootstrap does not yet create GitHub OIDC roles or a deployment pipeline; those follow an IAM design review.

The bucket aborts incomplete multipart uploads after seven days; it does not expire state versions. Checkov exceptions are recorded inline for event notifications (no approved destination), cross-region replication (only `af-south-1` is approved), and S3 server access logging (account CloudTrail data events are required before first deployment). These are explicit production blockers, not evidence that the controls already exist.
