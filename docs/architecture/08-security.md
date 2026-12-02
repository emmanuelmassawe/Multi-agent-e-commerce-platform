# Trust boundaries and STRIDE threat model

```mermaid
flowchart LR
  subgraph External[Untrusted external boundary]
    User[Merchant / customer]
    Vendors[Stores / carriers / LLM providers]
  end
  subgraph AppBoundary[Authenticated CLOS application boundary]
    Auth[JWT / RBAC / tenant context]
    API[API and request validation]
    Agents[Supervisor and agent tools]
    Guard[Input/output guardrails and PII minimization]
  end
  subgraph DataBoundary[Restricted data boundary]
    PG[(Postgres + RLS + audit + outbox)]
    Q[(Qdrant tenant-filtered index)]
    Redis[(Redis)]
  end
  subgraph RunnerBoundary[Isolated runner host]
    Typed[Read-only numeric summary tool]
    Sandbox[Ephemeral no-network Docker container]
    Typed --> Sandbox
  end
  User --> Auth --> API --> Guard --> Agents
  Vendors --> Guard --> Agents
  Agents --> Guard
  Agents --> PG
  Agents --> Q
  Agents --> Redis
  Agents -->|Scoped tool results| Guard
  Guard -->|Validated response| API
```

| Threat | Active control | Verification |
| --- | --- | --- |
| Spoofing and cross-tenant access | Authenticated tenant and customer identifiers scope repositories and vector search. | PostgreSQL RLS tests and isolated evidence fixtures |
| Untrusted instructions | Classifier accepts registered routes only. Tool summaries and retrieved excerpts pass content checks before aggregation or display. | Security policy evals |
| Disclosure | Run admission minimizes direct identifiers before queue storage and retains a fingerprint for idempotency. Model output is schema-checked and filtered. | Run-admission and output evals |
| Unauthorized benefits | Free-form discount or refund claims go to human review. Typed write actions retain their authorization and approval checks. | Output evals and approval workflow tests |
| Sandbox privilege and resource abuse | A dedicated Docker host runs a pinned image as a non-root user with a read-only root, no external network and bounded CPU, memory, PIDs, output and wall time. | Linux container isolation tests |
| Vulnerable runtime images | Digest-pinned base images, hash-locked Python dependencies, non-root runtime users, CycloneDX SBOMs and a CI scan of fixable critical vulnerabilities. | Image security CI job; runtime UID checks |
| Derived index outage | A Qdrant failure during customer-memory retrieval returns a retryable 503 problem and no fabricated answer. Other API routes remain available. | Outage response unit test and local Qdrant stop/restart drill |

The numeric summary tool is available to trusted code on a runner host. The API and ordinary workers have no Docker socket. Prompt rules are heuristic. New languages, provider versions and merchant-specific claims need representative evaluations before deployment.
