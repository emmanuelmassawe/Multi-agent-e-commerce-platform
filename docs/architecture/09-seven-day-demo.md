# Seven-day demo topology and lifecycle

The bounded demo from [ADR 0034](../adr/0034-seven-day-single-ec2-demo.md): one EC2 instance, no paid edge or data services, automatic self-stop at day 7.

## Deployment topology

```mermaid
flowchart TB
  subgraph AWS["AWS eu-north-1 — account 151620905426"]
    subgraph Foundation["Applied dev foundation (unchanged)"]
      VPC["VPC 10.20.0.0/16 — 3-AZ public / app / data subnets"]
      ECR[("ECR clos-dev/api and clos-dev/web — immutable demo-* tags")]
      State[("S3 state bucket + KMS — clos/demo/terraform.tfstate")]
      Budget["AWS Budgets USD 20 — 80 and 100 percent alerts"]
    end
    subgraph Instance["Single EC2 t3.small in public subnet — 7-day demo"]
      AutoStop["clos-demo-autostop systemd unit — halt at day 7"]
      Swap["2 GB swap"]
      subgraph Compose["Docker Compose stack"]
        Web[("Next.js dashboard — host port 80")]
        API[("FastAPI API — port 8000 internal")]
        Worker[("Celery worker and Beat")]
        PG[("PostgreSQL 16 + RLS")]
        Redis[("Redis cache and quotas")]
        MQ[("RabbitMQ broker")]
        Qdrant[("Qdrant vector index")]
      end
      Secrets[".env secrets generated at boot — never in state"]
    end
    SG["Security group — port 80 world, SSH optional"]
  end

  Browser["Visitor browser — HTTP only, no TLS"] --> SG --> Web
  Web -->|"/api/backend proxy"| API
  API --> PG
  API --> Redis
  API --> Qdrant
  Worker --> MQ
  Worker --> PG
  Worker --> Qdrant
  Worker --> Redis
  Instance --> ECR
  Instance --> State
  Budget -.->|alerts only| Foundation
  AutoStop -->|shutdown -h now| Instance
```

## Lifecycle

```mermaid
flowchart LR
  A["Day 0 — deploy_7day_demo.ps1 builds and pushes demo-* images"] --> B["terraform plan with Infracost cost review"]
  B --> C["terraform apply — instance boots, secrets generated"]
  C --> D["start.sh pulls images, migrates, seeds, waits for health"]
  D --> E["Day 1 to 6 — dashboard live at http public-ip"]
  E --> F{"ttl_days reached?"}
  F -->|no| E
  F -->|yes — day 7| G["autostop service runs shutdown -h now"]
  G --> H["Instance stopped — compute billing stops"]
  H --> I["destroy_7day_demo.ps1 — terraform destroy"]
  I --> J["State empty — no clos-demo-7day resources remain"]
```
