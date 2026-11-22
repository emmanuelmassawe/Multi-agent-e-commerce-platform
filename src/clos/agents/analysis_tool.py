"""A read-only typed tool for numeric summaries on a sandbox-equipped worker."""

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from clos.agents.tools import ToolContext, ToolSpec
from clos.domain.identity import RiskLevel


class SandboxPort(Protocol):
    async def run(self, source: str, data: bytes, *, seconds: int = 5) -> bytes: ...


class NumericSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: list[FiniteFloat] = Field(min_length=1, max_length=256)


class Summary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    count: int = Field(ge=1, le=256)
    minimum: FiniteFloat
    maximum: FiniteFloat


_SUMMARY = """
import json, sys
values = json.load(sys.stdin)["values"]
print(json.dumps({"count": len(values), "minimum": min(values), "maximum": max(values)}))
"""


def summary_tool(sandbox: SandboxPort) -> ToolSpec:
    async def summarize(body: BaseModel, context: ToolContext) -> object:
        data = NumericSeries.model_validate(body).model_dump_json().encode()
        raw = await sandbox.run(_SUMMARY, data)
        return Summary.model_validate_json(raw).model_dump()

    return ToolSpec(
        "summarize_values",
        NumericSeries,
        RiskLevel.READ,
        summarize,
        timeout_seconds=80,
        max_retries=0,
    )
