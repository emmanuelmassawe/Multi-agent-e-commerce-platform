# AWS cost evidence

No AWS cost figure has been measured. On 2026-12-07, the owner ran an account-backed Terraform 1.17.2 bootstrap plan in `eu-north-1`: **9 to add, 0 to change, 0 to destroy**. This is a resource count, not a cost estimate. The plan was not saved with `-out`, no apply has run, and `infracost` has not run. Costs are **not measured yet** for bootstrap, dev, staging or production. Do not treat configuration choices or public list prices as a budget.

After a private AWS account and remote state are configured, run `terraform plan -out=clos.tfplan` separately in each environment, then run Infracost against the plan and store the tool version, date, git SHA, region, environment and exact command alongside redacted outputs. Restrict access to binary plan files because they can contain sensitive values. Review NAT gateways, interface endpoints, storage, broker, database and observability charges before approval.
