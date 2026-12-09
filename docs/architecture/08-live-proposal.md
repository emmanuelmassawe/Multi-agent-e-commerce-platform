# Proposed live AWS topology

This is a planning diagram for [ADR 0033](../adr/0033-live-hosting-budget-gate.md), not deployed infrastructure. The boxes reflect the [cost floor fixture](../cost-scenarios/full-platform-model.md); security, redundancy, storage and usage costs omitted by that fixture still require a deployable Terraform plan.

```mermaid
flowchart LR
  User((Merchant)) --> DNS[DNS and HTTPS certificate]
  DNS --> WAF[WAF and public ALB]
  WAF --> API[API Fargate task]
  WAF --> Web[Web Fargate task]
  API --> DB[(PostgreSQL 16)]
  API --> Redis[(Redis)]
  API --> Q[(Qdrant on EC2 and EBS)]
  Worker[Worker Fargate task] --> MQ[(Amazon MQ RabbitMQ)]
  Beat[Beat Fargate task] --> MQ
  MQ --> Worker
  Worker --> DB
  Worker --> Q
  LF[Langfuse web and worker] --> CH[(ClickHouse on EC2 and EBS)]
  LF --> DB
  LF --> Redis
  API --> LF
  Worker --> LF
  API --> S3[(Private S3 buckets)]
  Worker --> S3
  Secrets[Secrets Manager] --> API
  Secrets --> Worker
  ECR[(Private ECR)] --> API
  ECR --> Web
  ECR --> Worker
  ECR --> Beat
  Net[Private subnet egress and endpoints] --> API
  Net --> Web
  Net --> Worker
  Net --> Beat
```

API, web, worker, Beat, database, cache, broker, vector index, trace systems and storage are intended to run in private subnets. The existing dev VPC has no NAT or paid interface endpoints; those routes must be planned and applied before any private ECS task is started. Public DNS, TLS, WAF and ALB must be implemented and tested before a merchant-facing URL is issued. Production high availability and Qdrant/Langfuse residency decisions remain open.
