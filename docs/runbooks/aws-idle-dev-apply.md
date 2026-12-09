# AWS bootstrap and idle dev apply

Scope: account `151620905426`, region `eu-north-1`, the Terraform `bootstrap` root and the idle `envs/dev` foundation. This procedure does not launch ECS tasks or deploy staging or production. The owner authorized applying this scope after the checks below pass. AWS Budgets sends alerts; it does not stop spending.

## Required preflight

1. Authenticate with `aws login --region eu-north-1`. Confirm `aws sts get-caller-identity --no-cli-pager` returns the intended account and inspect the account's Free plan service access. Stop if the account, region or required service access differs.
2. Confirm there are no pre-existing resources with the planned bucket names, KMS aliases, budget name, VPC or ECR names that Terraform does not manage. Never import or overwrite them silently.
3. Set the approved region, owner, cost center, unique state bucket name and private alert email as environment variables. Do not commit credentials, the email, plan files or state. The bootstrap plan must include the account-wide USD 20 budget and its 80% and 100% email alerts.
4. Review a fresh account-backed bootstrap plan and its JSON. Run `python scripts/check_idle_terraform_plan.py bootstrap <plan.json> --account 151620905426 --alert-email <private-email>`; the preflight requires 18 additions and no updates or deletes. Review the resource details and confirm that S3 state access has the required CloudTrail data-event logging before first deployment.
5. Run Infracost on the fresh plan with documented usage quantities, add existing account usage and review every unsupported resource. For this exact 18-resource bootstrap and 64-resource idle dev scope, run `python -m scripts.check_idle_dev_cost_review <bootstrap-report.json> <dev-report.json> <existing-secret-report.json>`. This narrow checker verifies resource counts, priced components, approved usage inputs and the reviewed unsupported constructs. The general `check_infracost_budget.py` still rejects unsupported dev entries. If the plan or report shape changes, stop and repeat the cost review.
6. Apply only the saved, reviewed bootstrap plan. Keep the local Terraform state private, then migrate and verify it in the encrypted, versioned S3 backend with lockfiles before creating the dev plan. Never discard the only state copy.
7. Initialize dev against that state bucket with a distinct state key. Produce a fresh account-backed dev plan and JSON. Run `python scripts/check_idle_terraform_plan.py dev <plan.json> --account 151620905426`, repeat pricing and the account-wide cost check, then apply only the saved dev plan.
8. Verify the created budget notifications, state lock/encryption, bucket protections, VPC routes, and zero running ECS tasks. Record actual AWS usage after deployment and compare it with the account target.

The plan-shape script is a narrow safety check. It does not replace inspection of IAM policies, account permissions, state migration, security logging or usage-based cost. Stop if any preflight fails.

## Current status (2026-12-09)

- AWS CLI browser login was renewed and the intended account was verified. Recheck immediately before apply because the session can expire.
- A fresh 18-addition bootstrap plan includes budget email notifications and state access auditing. Its saved plan and local state root are in a private temporary directory.
- The owner-approved usage profile and reviewed unsupported constructs produce a USD 4.693 priced monthly planning subtotal for bootstrap, idle dev and the existing secret. The narrow review checker passed. This is a scenario, not an AWS spending cap.
- Bootstrap apply completed with 18 additions and zero changes or destroys. The S3 state and audit buckets, KMS key, USD 20 budget and CloudTrail trail were created. State was migrated to `clos/bootstrap/terraform.tfstate` in the versioned, KMS-encrypted S3 bucket and read successfully through Terraform. Retain the private temporary local state copy until its backup and disposal are reviewed.
- A fresh account-backed idle dev plan passed the 64-addition shape check and the reviewed USD 4.693 monthly scenario check. Dev apply completed with 64 additions and zero changes or destroys. Its state is in `clos/dev/terraform.tfstate` with KMS encryption and versioning. A refreshed Terraform plan returned exit code 0 and `No changes`.
- AWS verification showed the 80% and 100% actual-cost budget alerts, CloudTrail logging enabled with state-bucket S3 object data events, no reported CloudTrail delivery error, and zero ECS tasks in `clos-dev`. The audit verifies the configuration; it does not establish future billing or application availability. No API or dashboard service is hosted yet.
