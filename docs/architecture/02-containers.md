# C4 container diagram

```mermaid
flowchart TB
  Merchant[Merchant dashboard]
  Web[Next.js dashboard and HTTP-only session proxy]
  API[FastAPI API and SSE / WebSocket]
  Worker[Celery workers and scheduler]
  Graph[Supervisor and agent graphs]
  PG[(PostgreSQL 16: source of truth and checkpoints)]
  Q[(Qdrant: derived vector index)]
  R[(Redis: cache and short-term memory)]
  MQ[(RabbitMQ)]
  LF[Langfuse]
  P[Prometheus]
  G[Grafana]
  Sand[Isolated Docker sandbox]
  Merchant --> Web --> API
  Web -->|tenant-scoped read models, approvals, SSE, settings| API
  API --> PG
  API -->|pause controls| R
  API --> MQ
  MQ --> Worker --> Graph
  Worker -->|check stop at graph nodes| R
  Graph --> PG
  Graph --> Q
  Graph --> Sand
  API --> LF
  Worker --> LF
  API --> P
  Worker --> P
  P --> G
```

