"""Local schema validation. No re-ask, model call or external validator service."""

import json
import os
from collections.abc import Callable
from functools import cache
from typing import Any

from clos.application.guardrails import PolicyViolation, inspect_text

_ROUTE_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "maxItems": 4,
    "uniqueItems": True,
    "items": {"enum": ["inventory", "pricing", "logistics", "support"]},
}
_ANSWER_SCHEMA = {
    "type": "object",
    "required": ["answer"],
    "additionalProperties": False,
    "properties": {"answer": {"type": "string", "minLength": 1, "maxLength": 8000}},
}


@cache
def _schema_backend() -> Callable[[object, dict[str, Any]], None]:
    # The schema SDK imports LiteLLM. All model pricing data must come from its package.
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    from guardrails.schema.validator import (  # type: ignore[import-untyped]
        SchemaValidationError,
        validate_payload,
    )

    def validate(value: object, schema: dict[str, Any]) -> None:
        try:
            validate_payload(value, schema)
        except SchemaValidationError:
            raise PolicyViolation("OUTPUT_SCHEMA") from None

    return validate


def warm_guardrails() -> None:
    """Load and check the offline validator before the worker starts accepting jobs."""
    _schema_backend()(["support"], _ROUTE_SCHEMA)


class LocalGuardrails:
    def request(self, text: str) -> str:
        return inspect_text(text)

    def evidence(self, text: str) -> str:
        return inspect_text(text, output=True)

    def routes(self, text: str) -> list[str]:
        if text.strip() == "out_of_scope":
            raise PolicyViolation("RESTRICTED_TOPIC")
        if len(text) > 100:
            raise PolicyViolation("OUTPUT_SCHEMA")
        routes = [name.strip() for name in text.split(",")]
        _schema_backend()(routes, _ROUTE_SCHEMA)
        return routes

    def answer(self, text: str) -> str:
        if len(text) > 16000:
            raise PolicyViolation("OUTPUT_SCHEMA")
        try:
            value = json.loads(text)
        except (ValueError, RecursionError):
            raise PolicyViolation("OUTPUT_SCHEMA") from None
        _schema_backend()(value, _ANSWER_SCHEMA)
        return inspect_text(str(value["answer"]), output=True)
