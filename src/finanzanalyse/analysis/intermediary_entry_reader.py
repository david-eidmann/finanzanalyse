"""Reads and checks one [[intermediary]] table of the intermediary catalog."""
from __future__ import annotations

import re

from .analysis_error import AnalysisError
from .intermediary import Intermediary

_ALLOWED = {"key", "label", "name", "creditor_ids", "booking_text", "name_merchant", "purpose_merchant",
            "services", "fallback", "unresolved_name"}
_KEY = re.compile(r"^[a-z0-9_]+$")


class IntermediaryEntryReader:
    def __init__(self, source: str, index: int, entry):
        self.source = source
        self.where = f"{source}: intermediary[{index}]"
        if not isinstance(entry, dict):
            raise AnalysisError(f"{self.where}: muss eine Tabelle sein")
        self.entry = entry

    def read(self) -> Intermediary:
        unknown = sorted(set(self.entry) - _ALLOWED)
        if unknown:
            raise AnalysisError(f"{self.where}: unbekannter Schlüssel '{unknown[0]}'")
        key = self._text("key", required=True)
        if not _KEY.match(key):
            raise AnalysisError(f"{self.where}.key: '{key}' – nur a-z, 0-9 und _ erlaubt")
        self.where = f"{self.source}: intermediary '{key}'"
        name = self._pattern("name", self.entry.get("name"))
        creditor_ids = frozenset(c.replace(" ", "").upper() for c in self._texts("creditor_ids"))
        if name is None and not creditor_ids:
            raise AnalysisError(f"{self.where}: braucht 'name' oder 'creditor_ids', um erkannt zu werden")
        return Intermediary(
            key=key, label=self._text("label", required=True), name_pattern=name, creditor_ids=creditor_ids,
            booking_text_pattern=self._pattern("booking_text", self.entry.get("booking_text")),
            name_merchant=self._merchant_patterns("name_merchant"),
            purpose_merchant=self._merchant_patterns("purpose_merchant"),
            services=self._services(), fallback=self._fallback(),
            unresolved_name=self._text("unresolved_name") or self._text("label", required=True))

    def _text(self, field: str, required: bool = False) -> str:
        value = self.entry.get(field)
        if value is None:
            if required:
                raise AnalysisError(f"{self.where}: Pflichtschlüssel '{field}' fehlt")
            return ""
        if not isinstance(value, str) or (required and not value.strip()):
            raise AnalysisError(f"{self.where}.{field}: muss ein nicht leerer Text sein")
        return value.strip()

    def _texts(self, field: str) -> list[str]:
        value = self.entry.get(field, [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise AnalysisError(f"{self.where}.{field}: muss eine Liste nicht leerer Texte sein")
        return value

    def _pattern(self, field: str, value) -> re.Pattern | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value:
            raise AnalysisError(f"{self.where}.{field}: muss ein regulärer Ausdruck (Text) sein")
        try:
            return re.compile(value, re.IGNORECASE)
        except re.error as e:
            raise AnalysisError(f"{self.where}.{field}: ungültiger regulärer Ausdruck '{value}' ({e})") from e

    def _merchant_patterns(self, field: str) -> tuple[re.Pattern, ...]:
        patterns = tuple(self._pattern(field, v) for v in self._texts(field))
        for p in patterns:
            if "merchant" not in p.groupindex:
                raise AnalysisError(f"{self.where}.{field}: '{p.pattern}' braucht die Gruppe (?P<merchant>...)")
        return patterns

    def _services(self) -> tuple[tuple[re.Pattern, str, str], ...]:
        value = self.entry.get("services", [])
        if not isinstance(value, list):
            raise AnalysisError(f"{self.where}.services: muss eine Liste von Tabellen sein")
        result = []
        for i, service in enumerate(value):
            where = f"{self.where}.services[{i}]"
            if not isinstance(service, dict) or set(service) != {"pattern", "merchant", "name"}:
                raise AnalysisError(f"{where}: braucht genau die Schlüssel pattern, merchant, name")
            if not all(isinstance(service[k], str) and service[k].strip() for k in ("merchant", "name")):
                raise AnalysisError(f"{where}: merchant und name müssen nicht leere Texte sein")
            result.append((self._pattern("services.pattern", service["pattern"]),
                           service["merchant"].strip(), service["name"].strip()))
        return tuple(result)

    def _fallback(self) -> tuple[str, str] | None:
        value = self.entry.get("fallback")
        if value is None:
            return None
        if (not isinstance(value, dict) or set(value) != {"merchant", "name"}
                or not all(isinstance(v, str) and v.strip() for v in value.values())):
            raise AnalysisError(f"{self.where}.fallback: braucht genau die Texte merchant und name")
        return value["merchant"].strip(), value["name"].strip()
