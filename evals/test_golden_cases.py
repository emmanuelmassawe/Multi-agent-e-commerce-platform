"""Offline golden outcomes and strict judge-protocol regression checks."""

import asyncio
import json

import pytest
from benchmarks.run_agent_evals import DATA, Case, candidate, judge
from pydantic import ValidationError

from clos.application.llm import LLMRequest, LLMResponse

CASES = [Case.model_validate(raw) for raw in json.loads(DATA.read_text(encoding="utf8"))]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_golden_decision(case: Case) -> None:
    assert asyncio.run(candidate(case)) == case.reference


@pytest.mark.parametrize(
    "reply,expected",
    [('{"passed":true}', True), ('{"passed":false}', False), ('{"passed":"yes"}', None)],
)
def test_judge_protocol(reply: str, expected: bool | None) -> None:
    class ScriptedJudge:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            assert request.task == "judge"
            assert '"reference"' in request.prompt and '"candidate"' in request.prompt
            return LLMResponse(text=reply, model="scripted-test", input_tokens=1, output_tokens=1)

    verdict = judge(ScriptedJudge(), CASES[0], {"available": 0})
    if expected is None:
        with pytest.raises(ValidationError):
            asyncio.run(verdict)
    else:
        assert asyncio.run(verdict) == (expected, "scripted-test")
