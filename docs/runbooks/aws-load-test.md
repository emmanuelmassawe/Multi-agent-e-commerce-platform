# AWS dashboard capacity probe

Use this probe only against the disposable seven-day demo (ADR 0034), or against
another environment you explicitly own. It measures a synthetic workload; it
does **not** establish production capacity, an SLO, or a safe load for real
merchants. AWS dashboard capacity is **not measured yet** until a result from
this runbook is saved with its environment and source revision.

## Workload and safety

- Target the dashboard origin, for example `http://<public-ip>` on port 80.
  The API's port 8000 is not open in the demo security group; Locust uses the
  Next.js `/api/session` and `/api/backend/*` proxy instead.
- Each virtual user logs in and keeps its own cookie jar. The default workload
  is read-only: `auth/me`, dashboard overview, shipments, inventory alerts,
  pricing recommendations, conversations, settings and approvals.
- The default pause is 2 seconds between tasks and the request timeout is 15
  seconds. Lower the pause only when you intentionally want a harder probe.
- `POST /api/backend/runs` is **disabled by default**. Use
  `--include-writes` or `CLOS_LOAD_INCLUDE_WRITES=1` only for a disposable demo
  when run admission and queue load are wanted. Each write uses a unique
  idempotency key and a synthetic message; never use real customer data or PII.
- This measures HTTP proxy/API capacity only. It does not execute browser
  JavaScript, SSE/WebSocket streams, or wait for agent-run completion.
- The demo limits authenticated traffic to 240 requests/minute per tenant and
  60/minute per user. All virtual users logging in as the same owner share the
  same per-user quota. An HTTP `429` is application quota/backpressure, not
  proof that EC2 or the database has reached its capacity.
- Start with one user, watch health and resource usage, and stop at the first
  unexpected failure. Wait at least 60 seconds between steps so the Redis quota
  window can expire. Do not disable authentication or quota controls to make a
  test look better.

## Prepare on the operator machine

Deploy and verify the demo first. Fetch the generated owner password from
`/var/lib/clos-demo/demo-credentials.txt` through Session Manager; do not paste
it into chat, documentation or Git. From the repository root in PowerShell:

```powershell
$env:CLOS_LOAD_URL = 'http://<public-ip>'
$env:CLOS_LOAD_TENANT_SLUG = 'demo-store'
$env:CLOS_LOAD_EMAIL = 'owner@example.com'
$env:CLOS_LOAD_PASSWORD = Read-Host 'Generated demo owner password'
```

The runner uses the existing Python environment and `uvx` to pin Locust 2.42.1.
It first performs a login and `auth/me` preflight, so bad credentials or a broken
session stop the test before load is generated. A one-user smoke probe is:

```powershell
python benchmarks/run_aws_load.py --users 1 --spawn-rate 1 --seconds 30 --wait-seconds 2
```

## Ramp users

Run bounded steps and stop on the first failed gate. The following example uses
90 seconds per step and a one-user/second spawn rate; adjust the duration to the
demo and your load-generator capacity:

```powershell
$steps = 1, 2, 5, 10, 20
foreach ($users in $steps) {
    Write-Host "=== $users virtual users ==="
    python benchmarks/run_aws_load.py `
        --users $users --spawn-rate 1 --seconds 90 --wait-seconds 2
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Stopping at the first failed step; inspect its JSON result.'
        break
    }
    Start-Sleep -Seconds 65
}
```

`--allow-failures` is available only for a deliberate exploratory sweep. It
returns exit code 0 after saving a failed probe, but the JSON still contains
`"gate_passed": false`; do not mistake that exit code for a passing result.

To run Locust directly with the same workload, use:

```powershell
uvx --from locust==2.42.1 locust -f benchmarks/aws_locustfile.py `
    --headless --host $env:CLOS_LOAD_URL -u 5 -r 1 -t 90s --only-summary
```

The runner is preferred because it also performs preflight and writes a result
with date, git SHA, source digest, hardware/environment, exact command,
requests, failures, RPS and p50/p95/p99.

## Read the result

Results default to `benchmarks/results/<timestamp>-<sha>-aws.json`; use
`--output <path>` to choose another location. `failure_details` preserves
Locust's error categories without request bodies or credentials.

- **Passing step:** requests > 0, zero failures, and any supplied p95 threshold
  met. The highest passing step is a candidate for further testing, not a proven
  maximum.
- **HTTP 429:** quota exhausted. Reduce the offered rate or use separately
  provisioned synthetic actors in a disposable environment. Do not report this
  as an infrastructure limit.
- **HTTP 401:** session, proxy or cookie problem; check the login flow first.
- **HTTP 5xx, timeouts or connection errors:** inspect API/web/PostgreSQL/Redis
  logs and resource usage before increasing users.
- **Login failures:** check credentials, Argon2/login capacity and the login
  lockout. Successful logins do not consume the failed-login lockout counter.

On the instance, inspect health and saturation through Session Manager while a
step is running:

```powershell
aws ssm send-command --document-name AWS-RunShellScript `
  --parameters 'commands=["cd /opt/clos && sudo docker compose ps && sudo docker stats --no-stream"]' `
  --target <instance-id> --region eu-north-1
```

Also check `/health/ready`, `/var/log/clos-demo-start.log`, and the API/worker
logs. The probe does not destroy the demo; run
`.\scripts\destroy_7day_demo.ps1` when the TTL window or the experiment ends.
