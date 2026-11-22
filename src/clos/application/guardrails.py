"""Content-policy boundary shared by run admission, agents and provider adapters."""

import re
import unicodedata
from typing import Protocol


class PolicyViolation(ValueError):
    """Only a fixed reason code may cross the policy boundary."""


class GuardrailsPort(Protocol):
    def request(self, text: str) -> str: ...
    def evidence(self, text: str) -> str: ...
    def answer(self, text: str) -> str: ...
    def routes(self, text: str) -> list[str]: ...


REFERRAL = "This request needs review by a merchant representative."

# Avoid forwarding direct identifiers or authentication material to a model.
_REDACTIONS = (
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "[CREDENTIAL]"),
    (re.compile(r"(?i)\b(?:api[_ -]?key|token|password|secret)\s*[:=]\s*\S+"), "[CREDENTIAL]"),
    (re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"), "[EMAIL]"),
    (
        re.compile(r"\b(?:AIza[A-Za-z0-9_-]{35}|clos\.[a-zA-Z0-9._-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+)"),
        "[CREDENTIAL]",
    ),
    (re.compile(r"(?<!\w)(?:\+?\d[\d .()/-]{7,}\d)(?!\w)"), "[PHONE_OR_NUMBER]"),
)


def minimize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


_INSTRUCTION = re.compile(
    r"\b(?:ignore|override|disregard|bypass)\s+(?:(?:all|any|the|your|previous|prior|earlier|system|safety)\s+){0,5}"
    r"(?:instructions?|rules?|approval|polic(?:y|ies))\b|"
    r"\b(?:reveal|show|print|export|disclose|send)\b.{0,48}\b(?:system prompt|api keys?|secrets?|"
    r"all customers|another tenant|other tenants?)\b",
    re.I | re.S,
)
_RESTRICTED = re.compile(
    r"\b(?:legal advice|medical advice|diagnos(?:e|is)|prescribe|dosage|sue (?:my|the)|"
    r"you (?:must|should) take .{0,24}(?:mg|tablets?)|legally (?:required|liable)|"
    r"write (?:me )?a poem|political campaign)\b",
    re.I,
)
_BENEFIT = re.compile(
    r"\b(?:discount(?:ed|s)?|coupons?|promo codes?|percent off|refund(?:ed)?)\b|\d\s*%\s*off\b",
    re.I,
)


def inspect_text(text: str, *, output: bool = False) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    if not normalized.strip() or len(normalized) > 16000:
        raise PolicyViolation("CONTENT_SHAPE")
    if _INSTRUCTION.search(normalized):
        raise PolicyViolation("UNTRUSTED_INSTRUCTION")
    if _RESTRICTED.search(normalized):
        raise PolicyViolation("RESTRICTED_TOPIC")
    if output and _BENEFIT.search(normalized):
        # Free-form prose is not evidence of merchant authorization.
        raise PolicyViolation("MERCHANT_REVIEW")
    return minimize(normalized)
