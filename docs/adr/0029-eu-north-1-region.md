# 0029. Use AWS Europe (Stockholm) for infrastructure planning

- Status: accepted
- Date: 2026-12-06
- Supersedes: [0023](0023-aws-region-and-residency.md)

## Context

ADR 0023 selected `af-south-1` after the owner approved Africa (Cape Town). The owner subsequently reported that the AWS Free plan account is set to `eu-north-1` and explicitly directed the project to use that region. No account-backed Terraform plan or deployment has run, so there is no existing regional workload to migrate.

## Decision drivers

Owner's current AWS account access, Free plan limitations, single-region Terraform configuration, data residency, service availability, latency, and cost.

## Options considered

1. Continue with `af-south-1`. This could require account changes and does not match the owner's latest instruction.
2. Use `eu-north-1` for infrastructure planning. This matches the owner's explicit instruction and current account region, while leaving production personal-data processing subject to legal review.
3. Support both regions now. This adds cross-region state and operations before a residency or disaster-recovery decision exists.

## Evidence

The owner explicitly selected `eu-north-1` on 2026-12-06. AWS lists [Europe (Stockholm) and its three AZ IDs](https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-availability-zones.html). AWS says [Free Tier credits can apply across participating global regions](https://aws.amazon.com/free/free-tier-faqs/), but account plan capabilities and eligible services must be checked before deployment. Region-specific latency and costs are **not measured yet**. Merchant/customer countries and lawful cross-border transfer basis remain unspecified in the [data inventory](../compliance/data-inventory.md).

## Decision

Accept option 2. Require `eu-north-1` explicitly in each Terraform root, with no default. Use `eun1-az1`, `eun1-az2`, and `eun1-az3` in the network foundation. The owner selected a region for infrastructure planning, not a legal determination that production customer data may be processed in Sweden.

## Consequences

Terraform examples, validation, state bootstrap, and deployment docs must use `eu-north-1`. No account-backed plan or apply is authorized by this ADR. Before production PII is stored or sent to a provider, confirm merchant/customer countries, transfer basis, LLM processing location, and applicable legal review. An AWS plan also needs account access, remote state, cost review, and owner/cost-center tags.
