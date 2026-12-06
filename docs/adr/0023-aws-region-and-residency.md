# 0023. AWS region and data residency

- Status: superseded by [0029](0029-eu-north-1-region.md)
- Date: 2026-12-02

## Context

The owner templates do not name merchant countries, retention periods, or an approved cross-border transfer basis. The data inventory contains customer identifiers and text. During Phase 11 the owner identified Africa and explicitly approved AWS Africa (Cape Town), `af-south-1`.

## Decision drivers

Merchant location, applicable law, AWS service availability, LLM processing location, latency, disaster recovery, and documented legal review.

## Options considered

1. Choose the nearest available AWS region now. This cannot establish lawful residency without knowing the merchants and transfer requirements.
2. Choose a single region with explicit owner approval for infrastructure planning, and separately gate production data processing on country-specific legal review.
3. Use separate regional deployments by merchant. This adds routing and operational complexity before tenant locations are known.

## Evidence

The [data inventory](../compliance/data-inventory.md) classifies customer and support data and records that country-specific residency is unspecified. The owner has identified Africa and approved `af-south-1`. AWS lists [Africa (Cape Town) with three AZs](https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-availability-zones.html), and [Amazon MQ has a regional endpoint there](https://docs.aws.amazon.com/general/latest/gr/amazon-mq.html). [Bedrock model availability and routing](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html) vary by region and inference mode. Latency and cost by region are **not measured yet**.

## Decision

Accept option 2 with `af-south-1` as the infrastructure region. Every Terraform root requires that exact region explicitly, with no default. This is the owner's infrastructure selection; it is not a legal conclusion about every merchant's cross-border data transfer. Production personal data remains gated on country-specific legal and provider-processing review.

## Consequences

An AWS plan can now target `af-south-1` once account access, remote state and owner/cost-center tags are configured. No real plan or deployment has run yet. The data-flow map and deployment diagram must remain aligned, and any region change requires a new ADR. Gemini processing location and specific merchant countries remain open compliance inputs.
