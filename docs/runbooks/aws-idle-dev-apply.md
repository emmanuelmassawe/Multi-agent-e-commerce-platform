# AWS bootstrap and idle dev apply

Scope: account `151620905426`, region `eu-north-1`, the Terraform `bootstrap` root and the idle `envs/dev` foundation. This procedure does not launch ECS tasks or deploy staging or production. The owner authorized applying this scope after the checks below pass. AWS Budgets sends alerts; it does not stop spending.

## Required preflight

1. Authenticate with `aws login --region eu-north-1`. Confirm `aws sts get-caller-identity --no-cli-pager` returns the intended account and inspect the account's Free plan service access. Stop if the account, region or required service access differs.
2. Confirm there are no pre-existing resources with the planned bucket names, KMS aliases, budget name, VPC or ECR names that Terraform does not manage. Never import or overwrite them silently.
3. Set the approved region, owner, cost center, unique state bucket name and private alert email as environment variables. Do not commit credentials, the email, plan files or state. The bootstrap plan must include the account-wide USD 20 budget and its 80% and 100% email alerts.
4. Review a fresh account-backed bootstrap plan and its JSON. Run `python scripts/check_idle_terraform_plan.py bootstrap <plan.json> --account 151620905426 --alert-email <private-email>`; the preflight requires ten additions and no updates or deletes. Review the resource details and confirm that S3 state access has the required CloudTrail data-event logging before first deployment.
5. Run Infracost on the fresh plan with documented usage quantities, add existing account usage and review every unsupported resource. A subtotal or the one-GB documents sensitivity case in `docs/costs.md` does not satisfy the USD 20 account target review. The automated budget checker must pass on complete bootstrap and dev reports.
6. Apply only the saved, reviewed bootstrap plan. Keep the local Terraform state private, then migrate and verify it in the encrypted, versioned S3 backend with lockfiles before creating the dev plan. Never discard the only state copy.
7. Initialize dev against that state bucket with a distinct state key. Produce a fresh account-backed dev plan and JSON. Run `python scripts/check_idle_terraform_plan.py dev <plan.json> --account 151620905426`, repeat pricing and the account-wide cost check, then apply only the saved dev plan.
8. Verify the created budget notifications, state lock/encryption, bucket protections, VPC routes, and zero running ECS tasks. Record actual AWS usage after deployment and compare it with the account target.

The plan-shape script is a narrow safety check. It does not replace inspection of IAM policies, account permissions, state migration, security logging or usage-based cost. Stop if any preflight fails.

## Current status (2026-12-09)

- AWS CLI's browser login session expired; a new login is pending.
- The old bootstrap plan omitted the budget email notifications and is unsuitable for apply.
- The dev Infracost report still has 13 unsupported resources and incomplete usage quantities; the cost gate rejects it.
- CloudTrail data-event logging for the state bucket has not been provisioned. The bootstrap runbook requires it before first deployment.
- No Terraform apply has been run.
