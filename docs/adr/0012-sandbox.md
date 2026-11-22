# 0012. Docker-based sandbox for untrusted execution

- Status: accepted for Phase 7
- Date: 2026-11-18

## Context

Any future code-execution tool must run without network access and with resource limits.

## Decision drivers

Isolation, network egress prevention, resource enforcement, auditability, and operational cost.

## Options considered

- Docker-based local runner; E2B adapter may be evaluated later.
- Execute code in the API or worker process.

## Evidence

The integration tests inspect interfaces, UID, read-only root flags, no-new-privileges and CPU, memory and PID limits inside a real Linux container. They also exercise the wall timeout, oversized output and a successful numeric summary. Run with `TEST_DOCKER_SANDBOX=1` and `uv run --locked pytest tests/integration/test_sandbox.py`. Hosting cost has not been measured.

## Decision

Expose a typed numeric-summary tool to trusted runner hosts through a sandbox port. Only vetted backend code supplies the program. Each invocation uses a new non-root container from a pinned Python image, with isolated networking, bounded resources, and no host data mounts.

## Consequences

Operators must provision the exact image on an isolated runner host. The public API has no code execution endpoint and the default service containers have no Docker daemon access. A failed runner invocation returns an error and never executes on the host interpreter.

