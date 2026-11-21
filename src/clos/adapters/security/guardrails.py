"""Local schema validation. No re-ask, model call or external validator service."""

import json
from typing import Any

from clos.application.guardrails import PolicyViolation, inspect_text

_ROUTE_SCHEMA = {
    "type": "array", "minItems": 1, "maxItems": 4, "uniqueItems": True,
    "items": {"enum": ["inventory", "pricing", "logistics", "support"]},
}
_ANSWER_SCHEMA = {
    "type":"object", "required":["answer"], "additionalProperties":False,
    "properties":{"answer":{"type":"string","minLength":1,"maxLength":8000}},
}


def _validate(value: object, schema: dict[str, Any]) -> None:
    from guardrails.schema.validator import SchemaValidationError, validate_payload

    try:
        validate_payload(value, schema)
    except SchemaValidationError:
        raise PolicyViolation("OUTPUT_SCHEMA") from None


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
        _validate(routes, _ROUTE_SCHEMA)
        return routes

    def answer(self, text: str) -> str:
        if len(text) > 16000:
            raise PolicyViolation("OUTPUT_SCHEMA")
        try:
            value = json.loads(text)
        except (ValueError, RecursionError):
            raise PolicyViolation("OUTPUT_SCHEMA") from None
        _validate(value, _ANSWER_SCHEMA)
        return inspect_text(str(value["answer"]), output=True)
