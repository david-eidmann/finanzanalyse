"""A value of a form field as a template or the command line writes it: literal text with placeholders in braces,
'{kontoinhaber.strasse_nr}', '{konto.iban:kompakt}', '{heute:ttmmjjjj}' (ValueReference); '{{' and '}}' are
literal braces. render() gives None as soon as one placeholder is empty - the caller then tries the next
candidate - so 'D-{kontoinhaber.plz}' never becomes 'D-'."""
from __future__ import annotations

import re
from typing import Callable

from .form_error import FormError
from .value_reference import ValueReference


class ValueExpression:
    _TOKEN = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")
    _INNER = re.compile(r"^\s*([a-z0-9_]+)(?:\.([a-z0-9_]+))?(?::([a-z.]+))?\s*$")

    def __init__(self, text: str):
        if not isinstance(text, str):
            raise FormError(f"{text!r}: Text erwartet")
        self.text = text
        self.parts: list[str | ValueReference] = self._parse(text)

    def references(self) -> list[ValueReference]:
        return [p for p in self.parts if isinstance(p, ValueReference)]

    def render(self, resolve: Callable[[ValueReference], str]) -> str | None:
        out = []
        for part in self.parts:
            if isinstance(part, ValueReference):
                value = resolve(part)
                if not value:
                    return None
                out.append(value)
            else:
                out.append(part)
        return "".join(out)

    @classmethod
    def _parse(cls, text: str) -> list:
        parts: list = []
        literal = []
        pos = 0
        for match in cls._TOKEN.finditer(text):
            literal.append(text[pos:match.start()])
            pos = match.end()
            token = match.group(0)
            if token in ("{{", "}}"):
                literal.append(token[0])
                continue
            if token in ("{", "}"):
                raise FormError(f"{text!r}: einzelne Klammer {token!r} - Platzhalter als {{rolle.feld}}, "
                                "eine Klammer als Text doppelt ({{ oder }})")
            inner = cls._INNER.match(match.group(1))
            if inner is None:
                raise FormError(f"{text!r}: {token} ist kein Platzhalter (erwartet {{rolle.feld}}, "
                                "{rolle.feld:format} oder {heute:format})")
            source, field, fmt = inner.groups()
            if (source == ValueReference.TODAY) != (field is None):
                raise FormError(f"{text!r}: {token} - erwartet {{rolle.feld}} oder {{heute}}")
            if literal:
                parts.append("".join(literal))
                literal = []
            parts.append(ValueReference(source, field, fmt))
        literal.append(text[pos:])
        if "".join(literal):
            parts.append("".join(literal))
        return parts
