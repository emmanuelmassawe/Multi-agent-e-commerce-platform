# Observability and evaluation

## Follow a run

Keep the Langfuse web and worker images on the same version when updating Compose.
After an update, check both service versions and run an ingestion smoke test.

Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in the local environment to the project key pair. For a new local instance the Compose headless initialization uses that same pair. Set `LANGFUSE_INIT_USER_EMAIL` and `LANGFUSE_INIT_USER_PASSWORD` to create a local organization owner when needed. Keep these values in the ignored environment file or a secret manager. Self-hosted Compose sends spans to the internal Langfuse web service. A worker running on the host defaults to `http://localhost:3000`. Set `LANGFUSE_BASE_URL` for another installation.

Start Compose after configuring the keys. Find an accepted run by removing the hyphens from its run UUID and opening that trace ID in the Langfuse project. Agent dispatches contain their tool attempts. Supervisor generations include the model and reported usage. Approval resumes and redeliveries share the run trace ID. The admission observation links to the API request trace shown in `X-Trace-ID`. Without project keys CLOS records local spans and skips network export. Investigate ingestion by checking the Langfuse web and worker logs, object storage health, ClickHouse and project-key pairing.

## Read operational metrics

Open the provisioned **Agent runs and approvals** dashboard in Grafana on localhost port 3001. Prometheus on localhost port 9090 shows scrape health and alert state. Compose generates a scrape token and shares it through a memory-backed volume. Host-only deployments can set `METRICS_SCRAPE_TOKEN` for the API and configure the same bearer token in Prometheus. Restrict both tools to authorized operators.

Apply the local PostgreSQL migrations and initialize LangGraph checkpoint tables as described in the [database runbook](local-database.md) before checking the private scrape. If the `clos-api` target returns HTTP 500 and the API log reports a missing table such as `async_jobs`, bring the schema to head and retry the scrape.

- **ClosBudgetExceeded** indicates an increase in budget stops within ten minutes. Inspect the tenant, budget type and run explanation before changing a limit.
- **ClosRunErrors** fires after two minutes above a ten-percent failure rate with at least ten completed or failed terminal outcomes in the ten-minute window. Inspect worker errors and provider availability.
- **ClosStuckRun** fires when a queued or running run is older than fifteen minutes for two minutes. Inspect the broker, delivery queue, worker and latest checkpoint. Approval waits have their own inbox.

Prometheus evaluates these rules locally. Delivery to an on-call receiver requires the deployment's Alertmanager configuration.

## Evaluate changes

Run `uv run --locked pytest evals/` and `uv run --locked python benchmarks/run_agent_evals.py` from the repository root. Each checked-in case must match its expected decision. CI archives the per-case JSON and JUnit output. To additionally evaluate the same synthetic cases with the configured Gemini model, use `uv run --locked python benchmarks/run_agent_evals.py --gemini`. Judge timeouts, invalid verdicts and rejected answers fail that run. The report records which judge ran. Model calls can consume provider quota.

See the [metric definitions](../metrics.md), [Langfuse OTLP ingestion](https://langfuse.com/integrations/native/opentelemetry) and [headless project setup](https://langfuse.com/self-hosting/administration/headless-initialization).
