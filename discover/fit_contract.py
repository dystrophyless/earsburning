"""Shared wire contract for Discover requirement checks."""

from dataclasses import dataclass
from typing import Literal, Protocol


RequirementKind = Literal["capability", "price", "platform", "limit", "other"]
Verdict = Literal["supported", "unsupported", "unknown"]

_FIELDS = {
    "name": {"type": "string", "minLength": 1},
    "kind": {"type": "string", "enum": ["capability", "price", "platform", "limit", "other"]},
    "must": {"type": "boolean"},
    "post_quote": {"type": "string"},
    "verdict": {"type": "string", "enum": ["supported", "unsupported", "unknown"]},
    "fact_quote": {"type": ["string", "null"]},
}

REQUIREMENTS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["requirements"],
    "properties": {
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": list(_FIELDS),
                "properties": _FIELDS,
            },
        }
    },
}

_JSON_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


@dataclass(frozen=True)
class Requirement:
    name: str
    kind: RequirementKind
    must: bool
    post_quote: str
    verdict: Verdict
    fact_quote: str | None


@dataclass(frozen=True)
class HardRuleFinding:
    """Evidence from the first #145 hard-rule decision, in post_text coordinates."""

    kind: Literal["price", "limit"]
    start: int
    end: int
    post_quote: str
    fact_quote: str
    reason: str


class FitCheckError(Exception):
    """A failed check. Callers supply a fixed failure category."""


class FitClient(Protocol):
    def __call__(self, title: str, excerpt: str, facts: tuple[str, ...]) -> list[Requirement]: ...


def _valid(value, schema):
    expected = schema["type"]
    types = (expected,) if isinstance(expected, str) else expected
    if not isinstance(value, tuple(_JSON_TYPES[name] for name in types)):
        return False
    if expected == "object":
        properties = schema["properties"]
        if not value.keys() >= set(schema["required"]):
            return False
        if not schema["additionalProperties"] and not value.keys() <= properties.keys():
            return False
        return all(_valid(value[name], field) for name, field in properties.items() if name in value)
    if expected == "array":
        return all(_valid(entry, schema["items"]) for entry in value)
    if expected == "string":
        return len(value) >= schema.get("minLength", 0) and ("enum" not in schema or value in schema["enum"])
    return True


def validate_response(payload: object) -> list[Requirement]:
    """Validate the entire decoded response before inspecting individual evidence."""
    if not _valid(payload, REQUIREMENTS_SCHEMA):
        raise FitCheckError("invalid_schema")
    return [Requirement(**entry) for entry in payload["requirements"]]
