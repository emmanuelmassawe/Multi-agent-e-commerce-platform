# 0027. Langfuse hosting on AWS

- Status: proposed
- Date: 2026-12-02

## Context

Compose runs Langfuse with its own PostgreSQL, ClickHouse, Redis and object store. A production AWS choice would affect data residency and operations.

## Decision drivers

Trace data location, PII minimization, operational complexity, availability, and measured cost.

## Options considered

1. Self-host Langfuse and its dependencies in the chosen AWS region.
2. Use Langfuse Cloud in an approved region, after vendor and transfer review.
3. Temporarily emit only local OpenTelemetry/Prometheus data in AWS; defer Langfuse until the trace data policy is approved.

## Evidence

Local observability works in Compose. The owner has not approved a trace-data region or sub-processor arrangement. AWS deployment cost and trace volume are **not measured yet**.

## Decision

Option 3 is proposed for the initial infrastructure foundation. Do not deploy Langfuse to AWS or send production traces to a cloud provider before residency and minimization review.

## Consequences

The AWS application deployment needs a documented tracing configuration and a later accepted hosting ADR. The decision does not remove local Langfuse support.
