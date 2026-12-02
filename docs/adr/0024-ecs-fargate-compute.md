# 0024. ECS Fargate for stateless application services

- Status: accepted
- Date: 2026-12-02

## Context

The API, web, Celery worker and Beat images already run as containers. Phase 11 needs a compute platform for these services. Qdrant storage is a separate decision.

## Decision drivers

Operational burden, private networking, task isolation, rolling deployments, scaling, and fit with the current containers.

## Options considered

1. ECS Fargate: managed task runtime with private networking and ECS deployment controls.
2. EKS: Kubernetes flexibility, with an additional control plane and cluster operations.
3. ECS on EC2: more host and capacity management, potentially useful after real workload sizing.

## Evidence

The master prompt names ECS Fargate as the default unless evidence favors EKS. Current images and health endpoints have been exercised locally. AWS documents [Fargate task storage and constraints](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-tasks-services.html). AWS workload costs, scaling limits and production latency are **not measured yet**.

## Decision

Use ECS Fargate for stateless API, web, worker and Beat services. Keep workloads in private app subnets. Use one-off tasks for migrations before a rolling service deployment. This decision does not place Qdrant on Fargate.

## Consequences

Task definitions, secret references, IAM roles and deploy circuit breakers belong in Terraform. The worker must be tested under task termination and broker redelivery on staging. EKS remains an alternative if measured operational needs justify a new ADR.
