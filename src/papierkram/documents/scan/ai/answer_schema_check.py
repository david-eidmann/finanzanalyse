"""Checks a parsed answer against the small JSON-schema subset the scan prompts use (object with required
properties and no others, string/integer/boolean/null types, enum, arrays of such objects). Structured output
makes a mismatch rare; when it happens the answer is a paid failure (InvalidTranscriptionResponseError)."""
from __future__ import annotations

TYPES = {"string": str, "integer": int, "boolean": bool, "array": list, "object": dict, "null": type(None)}


class AnswerSchemaCheck:
    @classmethod
    def problems(cls, value, schema: dict, path: str = "") -> list[str]:
        where = path or "Antwort"
        kinds = schema.get("type")
        if kinds is not None:
            kinds = kinds if isinstance(kinds, list) else [kinds]
            if not any(cls._is(value, k) for k in kinds):
                return [f"{where}: {type(value).__name__} statt {'/'.join(kinds)}"]
        if "enum" in schema and value not in schema["enum"]:
            return [f"{where}: {value!r} nicht in {schema['enum']}"]
        found: list[str] = []
        if isinstance(value, dict) and "properties" in schema:
            props = schema["properties"]
            found += [f"{where}: Feld {k!r} fehlt" for k in schema.get("required", ()) if k not in value]
            if schema.get("additionalProperties") is False:
                found += [f"{where}: Feld {k!r} unbekannt" for k in value if k not in props]
            for key, sub in props.items():
                if key in value:
                    found += cls.problems(value[key], sub, f"{path}.{key}" if path else key)
        if isinstance(value, list) and "items" in schema:
            for i, item in enumerate(value):
                found += cls.problems(item, schema["items"], f"{where}[{i}]")
        return found

    @staticmethod
    def _is(value, kind: str) -> bool:
        if kind == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        return isinstance(value, TYPES[kind])
