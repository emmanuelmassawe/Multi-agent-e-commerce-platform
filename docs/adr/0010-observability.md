# 0010. Langfuse, OpenTelemetry, and Prometheus observability

- Status: proposed
- Date: 2026-11-18

## Context

Agent runs need traces and cost visibility; services need standard telemetry and operational metrics.

## Decision drivers

Traceability, PII controls, metric portability, operational burden, and cost.

## Options considered

- Langfuse for agent tracing, OTel instrumentation, Prometheus metrics.
- A single proprietary observability suite.

## Evidence

The prescribed stack names the first option. Costs and comparative performance are not measured yet.

## Decision

Send allowlisted OTel spans from API and worker through the Langfuse OTLP HTTP endpoint.
A run UUID is the trace ID across queue delivery, retries and approval resumes.
Collect retained run, token and approval metrics from tenant-scoped PostgreSQL aggregates.
Collect short-lived tool attempts and business outcomes with the Prometheus client.
Restrict tenant-labelled metrics to the operational scrape credential.
Pin Langfuse web and worker to the same release. Their migrations and ingestion schema
must advance together.

## Consequences

Trace attributes exclude messages, credentials, tool arguments, returned evidence and exception text.
The local metrics collector needs readable worker counters. A deployment across hosts must scrape
each replica and aggregate in Prometheus. Persisted totals follow the data retention lifecycle.

