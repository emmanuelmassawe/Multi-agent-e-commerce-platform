# 0023. AWS region and data residency

- Status: proposed
- Date: 2026-12-02

## Context

The owner templates do not name merchant countries, a required storage location, retention periods, or an approved cross-border transfer basis. The data inventory contains customer identifiers and text. A default AWS region would silently make a compliance decision.

## Decision drivers

Merchant location, applicable law, AWS service availability, LLM processing location, latency, disaster recovery, and documented legal review.

## Options considered

1. Choose the nearest available AWS region now. This cannot establish lawful residency without knowing the merchants and transfer requirements.
2. Choose a single region after data-flow and legal review; require an explicit region input in every Terraform root in the meantime.
3. Use separate regional deployments by merchant. This adds routing and operational complexity before tenant locations are known.

## Evidence

The [data inventory](../compliance/data-inventory.md) classifies customer and support data and records that residency is unspecified. [Bedrock model availability and routing](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html) vary by region and inference mode. No merchant geography or legal decision has been supplied; latency and cost by region are **not measured yet**.

## Decision

Option 2 is proposed. Terraform has no default AWS region and cannot be planned or applied until an approved region is entered. The region and provider processing locations require legal and owner review before this ADR is accepted.

## Consequences

No real AWS plan or deployment is possible yet. Staging and production must not be created by guessing a region. The eventual choice must update this ADR, the data-flow map and the deployment diagram.
