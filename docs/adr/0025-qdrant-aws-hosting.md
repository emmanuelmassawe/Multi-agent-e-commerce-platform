# 0025. Qdrant hosting and persistent storage on AWS

- Status: proposed
- Date: 2026-12-02

## Context

Qdrant is a derived tenant-filtered index that must be recoverable from PostgreSQL. The master prompt mentions EBS or EFS persistence for a dedicated service, but storage semantics differ.

## Decision drivers

Supported durable storage, private access, residency, recovery, tenant isolation, measured retrieval latency and operational cost.

## Options considered

1. Self-host on EC2 with encrypted EBS block storage, private networking and snapshot/reindex recovery. High availability needs a Qdrant replication design.
2. Qdrant Managed Cloud with a private connection and approved region. This needs provider credentials, vendor review and a new adapter configuration.
3. Qdrant on ECS Fargate with EFS. Qdrant explicitly does not support network file systems; reject this option.

## Evidence

Qdrant's [installation requirements](https://qdrant.tech/documentation/operations/installation/) require block-level POSIX storage and say NFS-style network file systems are unsupported. AWS describes [EBS volumes attached to ECS service tasks as ephemeral](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/using_data_volumes.html). [Qdrant Managed Cloud](https://qdrant.tech/documentation/cloud/) offers a managed alternative. The local snapshot and reindex drills are documented in the [production runbook](../runbooks/production-hardening.md); production performance and cost are **not measured yet**.

## Decision

Propose option 1 for a private development deployment only. A production choice remains open until the region, replication, failure recovery and cost are reviewed. Do not use EFS for Qdrant.

## Consequences

The Terraform foundation must not imply a production-ready Qdrant service. A later accepted ADR and a recovery drill are required before the Qdrant module is wired into production.
