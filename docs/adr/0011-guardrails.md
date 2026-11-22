# 0011. Guardrails behind a replaceable interface

- Status: accepted for Phase 7
- Date: 2026-11-18

## Context

Inputs, outputs, retrieved content, and tool outputs require validation and prompt-injection defenses.

## Decision drivers

Injection resistance, schema validation, latency, false positives, and replaceability.

## Options considered

- NeMo Guardrails or Guardrails AI behind a project port.
- Custom-only validators with no replaceable provider boundary.

## Evidence

The local Guardrails AI schema adapter processed the fixed routing and response fixtures. The security evals exercise refusal, malformed output, identifier redaction, untrusted evidence and tenant isolation with a scripted model. Reproduce with `uv run --locked python benchmarks/run_security_evals.py`. No provider-to-provider accuracy comparison has been measured.

## Decision

Use Guardrails AI for local JSON schema checks behind `GuardrailsPort`. Apply local content rules before routing, before sending evidence to the model and before releasing answers. The classifier can return the out-of-scope sentinel. An invalid route or answer stops the run and retains its measured token usage.

## Consequences

Local validation uses no additional model calls or re-asks. Merchant policy remains independent of the SDK. Heuristic filters can miss novel phrasing or refer an ordinary request for review. The live Gemini quality and false-positive rates require representative merchant data.

