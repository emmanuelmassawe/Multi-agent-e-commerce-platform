"""Allowlisted OpenTelemetry observations shared by the API and graph worker."""

import base64
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from uuid import UUID

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.trace import Link, Span, SpanKind, StatusCode

from clos.application.llm import LLMPort, LLMRequest, LLMResponse
from clos.config import settings

_run: ContextVar[tuple[UUID, UUID] | None] = ContextVar("clos_run", default=None)


class RunIdGenerator(RandomIdGenerator):
    def generate_trace_id(self) -> int:
        run = _run.get()
        return run[1].int if run else super().generate_trace_id()


@lru_cache(maxsize=2)
def _provider(pid: int) -> TracerProvider:
    # Celery children create their own batch processor after fork.
    provider = TracerProvider(
        id_generator=RunIdGenerator(),
        resource=Resource({"service.name": os.getenv("OTEL_SERVICE_NAME", "clos")}),
    )
    if settings.langfuse_public_key and settings.langfuse_secret_key:
        credentials = (
            settings.langfuse_public_key + ":" + settings.langfuse_secret_key.get_secret_value()
        )
        authorization = base64.b64encode(credentials.encode()).decode("ascii")
        exporter = OTLPSpanExporter(
            endpoint=settings.langfuse_base_url.rstrip("/") + "/api/public/otel/v1/traces",
            headers={
                "Authorization": f"Basic {authorization}",
                "x-langfuse-ingestion-version": "4",
            },
            timeout=5,
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


@contextmanager
def observation(
    name: str, category: str, *, root: bool = False, kind: SpanKind = SpanKind.INTERNAL
) -> Iterator[Span]:
    run = _run.get()
    attrs = {"langfuse.observation.type": category}
    if run:
        attrs.update(
            {
                "langfuse.trace.name": "supervisor.run",
                "langfuse.trace.metadata.tenant_id": str(run[0]),
                "langfuse.trace.metadata.run_id": str(run[1]),
            }
        )
    current = trace.get_current_span().get_span_context()
    links = [Link(current)] if root and current.is_valid else []
    tracer = _provider(os.getpid()).get_tracer("clos")
    with tracer.start_as_current_span(
        name,
        context=Context() if root else None,
        kind=kind,
        attributes=attrs,
        links=links,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except BaseException:
            span.set_status(StatusCode.ERROR)
            raise


@contextmanager
def run_observation(tenant: UUID, run: UUID, name: str) -> Iterator[Span]:
    token = _run.set((tenant, run))
    try:
        with observation(name, "agent", root=True) as span:
            yield span
    finally:
        _run.reset(token)


def flush_observations() -> None:
    """Deliver completed worker spans before a short-lived job releases its process."""
    _provider(os.getpid()).force_flush(timeout_millis=10_000)


class ObservedLLM:
    def __init__(self, provider: LLMPort) -> None:
        self.provider = provider

    async def complete(self, request: LLMRequest) -> LLMResponse:
        with observation("llm." + request.task, "generation") as span:
            result = await self.provider.complete(request)
            span.set_attribute("langfuse.observation.model.name", result.model)
            span.set_attribute(
                "langfuse.observation.usage_details",
                json.dumps(
                    {
                        "input": result.input_tokens,
                        "output": result.output_tokens,
                        "total": result.input_tokens + result.output_tokens,
                    }
                ),
            )
            if result.cost_usd is not None:
                span.set_attribute(
                    "langfuse.observation.cost_details", json.dumps({"total": result.cost_usd})
                )
            return result
