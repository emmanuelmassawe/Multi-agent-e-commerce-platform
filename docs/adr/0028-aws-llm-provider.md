# 0028. LLM provider for AWS deployment

- Status: proposed
- Date: 2026-12-02

## Context

The owner requested Gemini free tier with fallback keys. The application already uses `LLMPort`. An AWS deployment could instead use Bedrock, but model and region choices have privacy implications.

## Decision drivers

Owner preference, region and processing location, model quality, free-tier limits, PII controls and cost.

## Options considered

1. Continue Gemini through the existing adapter and key fallback after a privacy and transfer review.
2. Add a Bedrock adapter with in-region inference where a suitable model is available.
3. Support both behind `LLMPort` after representative evals and cost measurements.

## Evidence

The owner template names Gemini free tier. AWS documents [Bedrock model availability by region and inference mode](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html). No production residency review, real-LLM evaluation or cost comparison has been completed.

## Decision

Option 1 remains the existing development behavior. The production AWS choice is proposed and cannot be accepted until region, data transfer and model evaluation are resolved. Terraform must not invent a Gemini key or grant broad Bedrock access.

## Consequences

The infrastructure can define secret references but cannot enable live production LLM calls yet. Any Bedrock adapter would require a separate tested implementation and prompt evals.
