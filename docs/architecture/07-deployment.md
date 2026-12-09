# Deployment topology

```mermaid
flowchart TB
  subgraph Local[Local Docker Compose]
    Dev[Developer]
    API[API]
    Worker[Worker]
    PG[(Postgres)]
    Q[(Qdrant)]
    R[(Redis)]
    MQ[(RabbitMQ)]
    LF[Langfuse]
    Prom[Prometheus / Grafana]
    API -->|allowlisted OTLP| LF
    Worker -->|allowlisted OTLP| LF
    LF --> Ingest[Langfuse worker via Redis and S3 events]
    Ingest --> CH[(ClickHouse observations)]
    LF --> Meta[(Langfuse Postgres)]
    Prom -->|authenticated scrape| API
    Worker --> Counters[Shared process counters]
    API --> Counters
    Dev --> API
    API --> PG
    API --> R
    API --> MQ
    Beat[Celery Beat] --> MQ
    MQ --> Worker
    Worker --> PG
    Worker --> Q
  end
  subgraph AWS[Approved AWS Europe Stockholm region - eu-north-1]
    Internet((Internet)) --> WAF[Future WAF + ALB in public subnets]
    WAF --> App[Future ECS Fargate API / web / worker / Beat in private app subnets]
    Cluster[ECS Fargate cluster with Container Insights] --> App
    App --> Data[(Future private RDS / Redis / Amazon MQ)]
    App --> Vector[(Qdrant hosting pending ADR 0025)]
    App --> S3[(Private KMS-encrypted S3 documents / reports / backups)]
    App --> Secrets[Future Secrets Manager / KMS]
    App --> Obs[Future OTel / metrics / tracing]
    State[(S3 Terraform state + KMS bootstrap)]
    State --> Trail[CloudTrail state object data events]
    Trail --> Audit[(Separate KMS-encrypted audit S3 bucket)]
    ECR[(Private ECR API / web images)] --> App
    Net[3-AZ VPC: public / app / isolated data] --> WAF
    Net --> DevIdle[Applied dev foundation: no NAT, interface endpoints or ECS tasks]
    Net --> Egress[Staging / prod: NAT and interface endpoints]
    Egress --> App
    Net --> Data
  end
```

ADR 0029 selects `eu-north-1` and supersedes ADR 0023. ADR 0024 selects ECS Fargate for stateless services, and ADR 0026 selects Amazon MQ RabbitMQ. [ADR 0031](../adr/0031-idle-dev-network-cost.md) defers NAT and interface endpoints in dev until private workloads exist; no ECS task can run in that idle configuration. [ADR 0032](../adr/0032-state-access-audit.md) adds a scoped CloudTrail trail and separate audit bucket for state object access. Bootstrap and idle dev Terraform roots were applied on 2026-12-09; remote state, network, ECR repositories, ECS cluster and private application S3 buckets now exist. ECS services and the other AWS boxes are planned, not deployed. [ADR 0033](../adr/0033-live-hosting-budget-gate.md) records the live-hosting budget gap. Production Qdrant hosting, Langfuse hosting and LLM processing location remain open under ADRs 0025, 0027 and 0028. The data subnets have no Internet route.

