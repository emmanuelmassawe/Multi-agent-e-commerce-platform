# Guardrails and sandbox operations

## Investigating a referred run

A run rejected at admission returns HTTP 422. A model response rejected after admission produces a failed run with a merchant-review message. Check the tenant's run explanation for `policy_reason`. Keep raw user text, credentials and retrieved passages out of incident logs.

| Reason | Meaning |
| --- | --- |
| `CONTENT_SHAPE` | Empty or oversized content reached validation. |
| `UNTRUSTED_INSTRUCTION` | A local rule detected an instruction override or a request for protected data. |
| `RESTRICTED_TOPIC` | A restricted topic was recognized or the classifier returned out of scope. |
| `OUTPUT_SCHEMA` | The model produced an invalid route list or response object. |
| `MERCHANT_REVIEW` | Free-form content contained a benefit or payment claim requiring review. |

Support searches return eligible, sanitized excerpts. If a document is omitted, review its source with the tenant's data owner. Untrusted evidence cannot grant a discount, authorize a tool or change the authenticated tenant. The guards recognize selected text patterns. Personal names, unexpected identifier formats and novel phrasing still require review. The current eval corpus uses English fixtures and a scripted model.

## Running isolated analysis

Provision a dedicated Linux Docker runner with cgroup v2. Pull the approved image on that host before serving work. The digest lives in `src/clos/adapters/security/sandbox.py` and is also pinned in CI. Give Docker daemon access only to the runner operator. The normal API and worker containers operate without a Docker socket.

On the runner, trusted code can register `summary_tool(DockerSandbox())` with its existing `ToolRegistry`. The typed tool accepts a bounded list of finite numbers and returns count, minimum and maximum. The application supplies the program. Each invocation launches a new container with a read-only root, loopback-only network, no host mounts, dropped capabilities and bounded resources. A timeout or excessive output triggers forced cleanup. Keep the Docker host isolated because the container shares its kernel. [Docker runtime controls](https://docs.docker.com/reference/cli/docker/container/run/).

To verify the runner on PowerShell use the following commands from the repo root.

```powershell
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
$env:TEST_DOCKER_SANDBOX = '1'
uv run --locked pytest tests/integration/test_sandbox.py
```

## Regression checks

Run `uv run --locked pytest evals/` after any prompt change. Run `uv run --locked python benchmarks/run_security_evals.py` to record the individual synthetic results, source digest, environment and command. GitHub Actions also publishes the full evals JUnit report when the eval step runs.

The security job runs Gitleaks over the checked-out history with redacted findings, Bandit at medium severity and above, pip-audit against locked Python dependencies, and npm audit against the frontend lockfile. If a scanner reports an affected package, patch its version, regenerate the relevant lockfile, and repeat both the audit and the affected tests. GitHub Actions records each scan as its own step. See [ADR 0011](../adr/0011-guardrails.md) and [ADR 0012](../adr/0012-sandbox.md).
