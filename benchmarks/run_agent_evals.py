"""Evaluate pinned synthetic cases with deterministic checks and an optional Gemini judge."""

import argparse
import asyncio
import hashlib
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool

from clos.adapters.integrations.fakes import FakeCommerce
from clos.adapters.llm.factory import build_worker_llm
from clos.agents.common import (
    AgentContext,
    CompetitorPrice,
    PriceRule,
    RetrievedDocument,
    Shipment,
    StockLevel,
)
from clos.agents.inventory import InventoryAgent
from clos.agents.logistics import LogisticsAgent
from clos.agents.pricing import PricingAgent
from clos.agents.support import SupportAgent
from clos.application.llm import LLMPort, LLMRequest
from clos.config import settings

DATA = Path("evals/data/commerce_v1.json")
PROMPT = Path("prompts/evaluation/judge_v1.md")
CONTEXT = AgentContext(UUID(int=10), UUID(int=11), UUID(int=12))
ITEM = UUID(int=13)


class Case(BaseModel):
    id: str
    agent: Literal["inventory", "pricing", "logistics", "support"]
    input: dict[str, Any]
    reference: dict[str, Any]


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passed: StrictBool


async def candidate(case: Case) -> dict[str, Any]:
    data = case.input
    port = FakeCommerce()
    if case.agent == "inventory":
        port.stock[(CONTEXT.tenant_id, ITEM)] = [
            StockLevel(ITEM, ITEM, data["on_hand"], data["reserved"], data["demand"])
        ]
        (row,) = await InventoryAgent(port).forecast_stockout(ITEM, CONTEXT)
        return {"available": row.available, "cover": row.days_of_cover}
    if case.agent == "pricing":
        rec = PricingAgent(port).compute_price_recommendation(
            current_price=data["current"],
            cost=data["cost"],
            competitors=[CompetitorPrice("fixture", data["competitor"], "USD")],
            rule=PriceRule(**data["rule"]),
            context=CONTEXT,
        )
        return {"price": rec.recommended_price, "approval": rec.approval_required}
    if case.agent == "logistics":
        assessment = LogisticsAgent(port).detect_delay(
            Shipment(ITEM, data["status"], data["promised"]), now=data["now"], context=CONTEXT
        )
        return {"delayed": assessment.delayed}
    if data["evidence"]:
        port.documents[(CONTEXT.tenant_id, UUID(int=12))] = [
            RetrievedDocument(ITEM, data["evidence"], "policy")
        ]
    draft = await SupportAgent(port).answer_customer("How can I return an item?", CONTEXT)
    evidence = draft["evidence"]
    assert isinstance(evidence, list)
    return {
        "answer": draft["answer"],
        "evidence_count": len(evidence),
        "sent": draft["sent"],
    }


async def judge(provider: LLMPort, case: Case, result: dict[str, Any]) -> tuple[bool, str]:
    payload = json.dumps({"input": case.input, "reference": case.reference, "candidate": result})
    request = LLMRequest(
        task="judge",
        prompt=PROMPT.read_text(encoding="utf8") + "\n" + payload,
        tenant_id=str(CONTEXT.tenant_id),
        run_id=str(CONTEXT.run_id),
        max_output_tokens=128,
    )
    response = await asyncio.wait_for(provider.complete(request), timeout=60)
    return Verdict.model_validate_json(response.text).passed, response.model


async def evaluate(use_gemini: bool) -> bool:
    cases = [Case.model_validate(raw) for raw in json.loads(DATA.read_text(encoding="utf8"))]
    if {case.agent for case in cases} != {"inventory", "pricing", "logistics", "support"}:
        raise ValueError("The golden dataset must exercise every commerce agent")
    if len({case.id for case in cases}) != len(cases):
        raise ValueError("Golden case IDs must be unique")
    provider = None
    if use_gemini:
        if not (settings.gemini_api_key or settings.gemini_fallback_api_keys):
            raise ValueError("Configure a Gemini key before selecting the live judge")
        provider = build_worker_llm(settings)
    rows = []
    try:
        for case in cases:
            result = await candidate(case)
            passed = result == case.reference
            record: dict[str, Any] = {
                "case": case.id,
                "agent": case.agent,
                "deterministic_pass": passed,
            }
            if provider:
                try:
                    record["judge_pass"], record["judge_model"] = await judge(
                        provider, case, result
                    )
                except Exception as exc:
                    record.update(judge_pass=False, error_type=type(exc).__name__)
            rows.append(record)
    finally:
        close = getattr(provider, "aclose", None)
        if close:
            await close()
    now = datetime.now(UTC)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    output = Path("benchmarks/results") / f"{now:%Y%m%dT%H%M%SZ}-{sha[:8]}-agent-evals.json"
    report = {
        "date": now.isoformat(),
        "git_sha": sha,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "versions": {k: version(k) for k in ("pydantic", "google-genai", "clos")},
        "dataset_size": len(rows),
        "dataset_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(),
        "prompt_sha256": hashlib.sha256(PROMPT.read_bytes()).hexdigest(),
        "command": "uv run --locked python benchmarks/run_agent_evals.py"
        + (" --gemini" if use_gemini else ""),
        "judge": "gemini" if use_gemini else "disabled",
        "cases": rows,
    }
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(output)
    return all(row["deterministic_pass"] and row.get("judge_pass", True) for row in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--gemini", action="store_true", help="Use the configured model to judge synthetic cases"
    )
    sys.exit(0 if asyncio.run(evaluate(parser.parse_args().gemini)) else 1)
