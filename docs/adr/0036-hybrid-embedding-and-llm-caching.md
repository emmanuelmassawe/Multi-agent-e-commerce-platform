# 0036. Hybrid embedding and LLM response caching

- Status: accepted
- Date: 2026-12-09

## Context

Two repeated computations had no cache:

- The local hashed embedding (`features()`, blake2s token hashing into a
  256-dim dense + sparse vector) is recomputed for every Qdrant upsert
  passage and every query, even when the same text was embedded moments
  earlier by another request or worker.
- Every supervisor run called the Gemini provider for classify/aggregate
  completions with no response reuse: identical or near-identical prompts
  (retries, repeated dashboard actions, multi-agent fan-out of the same
  intent) paid full latency and token cost each time.

The Redis session cache already covers customer *memory summaries*; neither
of the above had an equivalent.

## Decision drivers

- Cut repeated latency and Gemini token spend without changing any external
  contract (`LLMPort` stays the boundary).
- Never let a cache outage break inference or ingestion: both caches must be
  fail-open, because recomputation is always available as a fallback.
- Tenant isolation by construction: no cross-tenant replay, ever.
- Reuse infrastructure already in the stack (Redis) — no new services, no
  new vector database.
- Keep staleness bounded and observable: short TTLs, conservative
  similarity, token counts preserved so budgets and usage records stay
  truthful on cache hits.

## Options considered

1. Redis-only embedding cache (no process tier) — rejected: a Redis round
   trip (~1 ms) can exceed the cost of the pure-function embedding itself
   (~µs), so a local tier is required for the cache to pay off.
2. Qdrant-backed semantic LLM cache — rejected: the LLM path would gain a
   hard dependency on Qdrant availability, and the worker's hot path should
   only need Redis.
3. Neural embedding model for semantic matching — rejected for now: adds a
   model runtime and weights to every process for marginal gain over the
   feature-space similarity the stack already computes; revisit if
   paraphrase hit rates prove insufficient.
4. Hybrid tiers (chosen): process LRU over Redis for embeddings; exact
   SHA-256 replay plus a bounded feature-space similarity bucket for LLM
   responses.

## Decision

**Embedding cache — `HybridEmbeddingCache` (`adapters/embedding_cache.py`,
port `EmbeddingCachePort`):**

- **L1**: in-process `OrderedDict` LRU (2 048 entries) — hits cost
  microseconds with zero I/O.
- **L2**: Redis `clos:emb:<sha256>` with a 24 h TTL; keys are digests of
  the normalised (casefolded, whitespace-collapsed) text, matching
  `features()` semantics so spacing/case variants share one entry.
- **Compute last**: any Redis error or corrupt entry falls through to the
  pure `features()` function — the cache can never block retrieval or
  ingestion. Serialisation round-trips dense floats and sparse int keys
  exactly.
- Wired into `QdrantVectorStore` (upsert passages + query) via
  `memory_runtime`, which already owns the Redis client.

**LLM response cache — `HybridLLMCache` + `CachingLLM`
(`adapters/llm/cache.py`, port `LLMCachePort`):**

- **Exact tier**: `clos:llm:exact:sha256(tenant, task, prompt)` → full
  `LLMResponse` JSON, 600 s TTL. Hits replay the original token counts, so
  `BudgetEnforcer` and `usage_records` behave exactly as for a live call.
- **Semantic tier**: per `(tenant, task)` Redis hash bucket of the last 64
  candidates (entry = prompt dense vector + response + timestamp, bucket
  TTL 600 s). A lookup computes the query's feature vector and returns the
  best candidate at cosine ≥ **0.97**, skipping entries older than the
  semantic window. Similarity is feature-space (token-overlap weighted
  hashed vectors) — a conservative paraphrase matcher, not a neural
  embedding; tenant and task scoping make cross-tenant or cross-task replay
  impossible by construction.
- **`CachingLLM`** wraps any `LLMPort` (inside the factory, below
  `ObservedLLM`): cache errors on read or write are swallowed and the
  provider path always runs — fail-open in both directions.
- Wired in `build_worker_llm(settings, cache=...)`; the Celery worker holds
  one process-wide cache (`_shared_llm_cache`) so its Redis client is
  created once per worker process. Local/test environments keep working
  with `cache=None`.

## Consequences

- Repeated classify/aggregate prompts within ten minutes replay from Redis:
  lower latency and zero duplicate token spend; identical prompts across
  worker processes share one entry.
- Near-paraphrases (cosine ≥ 0.97 in feature space) also replay; the
  threshold plus the short TTL bounds the risk of serving a response to a
  subtly different prompt, and every hit still passes the same output
  guardrails (`policy.routes`, evidence screening) as a live response.
- A Redis outage degrades to today's behaviour exactly: embeddings
  recompute locally, LLM calls go straight to the provider.
- No topology change: both caches live inside the existing Redis and
  behind the existing `LLMPort`/vector-store ports, so no diagram or
  deployment change is required.
- Cache entries contain prompt/response text scoped by tenant in the key
  and value; Redis is the same already-trusted store used for session
  summaries and quotas, with TTLs bounding retention.
