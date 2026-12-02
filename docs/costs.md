# AWS cost evidence

No AWS cost figure has been measured. The Phase 11 Terraform foundation has not been planned against the approved `af-south-1` region in an AWS account, and `infracost` has not run. Costs are **not measured yet** for dev, staging or production. Do not treat configuration choices or public list prices as a budget.

After a private AWS account and remote state are configured, run `terraform plan -out=clos.tfplan` separately in each environment, then run Infracost against the plan and store the tool version, date, git SHA, region, environment and exact command alongside redacted outputs. Restrict access to binary plan files because they can contain sensitive values. Review NAT gateways, interface endpoints, storage, broker, database and observability charges before approval.
