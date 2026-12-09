# 0031. Defer paid dev egress until workloads exist

- Status: accepted
- Date: 2026-12-08

## Context

The owner set a USD 20 per month target for the entire AWS account and is building a production-grade portfolio. The first dev Terraform plan defines a network, ECR repositories, an ECS cluster and private S3 buckets, but no ECS tasks or services. Its Infracost priced subtotal is already above the account target. No AWS infrastructure has been applied.

The owner explicitly reconfirmed the idle foundation scope on 2026-12-09. No ECS tasks are part of the current AWS dev deployment scope.

## Decision drivers

Stay within the owner's account target, preserve private app and isolated data subnets, avoid paying for idle network egress, and make the precondition for future private ECS services explicit.

## Options considered

1. Keep a NAT gateway and four interface endpoints in three AZs before workloads exist. This provides egress capacity now but exceeds the target in the measured plan.
2. Omit NAT, app default routes and interface endpoints in dev until private workloads are introduced. Keep the private subnets, route tables, S3 gateway endpoint and flow logs. Reintroduce the required egress paths in a reviewed plan before deploying ECS tasks.
3. Put dev workloads in public subnets to avoid NAT and endpoints. This conflicts with the project's private-workload architecture rule.

## Evidence

The reproducible plan and scan are recorded in [cost evidence](../costs.md#dev-plan-cost-evidence--2026-12-08). The 77-resource dev plan produced an Infracost priced subtotal of USD 127.56 per month, including USD 91.98 for VPC interface endpoints and USD 33.58 for the NAT gateway. Thirteen resources were unsupported by that scan, and usage-dependent charges were not supplied, so this is an incomplete subtotal. It already exceeds the USD 20 account target. No private ECS task currently exists in Terraform.

## Decision

Accept option 2 for the idle dev foundation. Dev provisions zero NAT gateways, no app default route and no interface endpoints. Staging and production keep three NAT gateways and the interface endpoints. Do not deploy private ECS tasks in dev until network egress, ECR image pulls, logs and secret access have a reviewed plan and cost estimate. This decision does not claim that the full platform can run for USD 20 per month.

## Consequences

The dev private app subnets have no general outbound path; the isolated data subnets remain isolated. An ECS cluster and ECR repositories may exist without running tasks. Future workload work must add and test suitable private egress, update the deployment diagram, and pass an account-wide cost review before deployment. The bootstrap and other account costs still need measurement. No Terraform apply is authorized by this ADR.
