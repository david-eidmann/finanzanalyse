"""Wallet passes (pkpass: tickets, boarding passes, coupons): the fields of pass.json.

Rules: ZipParts reads pass.json (JSON, a BOM tolerated); lines for organization, description, logo text,
serial number, relevant and expiry date, voided, the barcode message(s), then every field of the one
style key present (eventTicket, boardingPass, coupon, storeCard, generic) in the groups header, primary,
secondary, auxiliary and back fields as 'label: value'. A localised label or value (a key of
de.lproj/pass.strings, else en.lproj/pass.strings) is replaced by its text. No pass.json or invalid JSON
-> unreadable."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .text_decoding import TextDecoding
from .zip_parts import ZipParts


class PkpassReader(LocalTextReader):
    STYLES = ("eventTicket", "boardingPass", "coupon", "storeCard", "generic")
    GROUPS = ("headerFields", "primaryFields", "secondaryFields", "auxiliaryFields", "backFields")
    SIMPLE = (("organizationName", "Organisation"), ("description", "Beschreibung"), ("logoText", "Logotext"),
              ("serialNumber", "Seriennummer"), ("relevantDate", "Relevantes Datum"),
              ("expirationDate", "Gültig bis"))
    STRING = re.compile(r'"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;')

    def read(self, path: Path) -> ExtractedText:
        with ZipParts(path) as parts:
            if not parts.has("pass.json"):
                raise UnreadableDocumentError(f"{path.name}: kein Wallet-Pass (pass.json fehlt)")
            try:
                data = json.loads(TextDecoding.decode(parts.read("pass.json")))
            except ValueError:
                raise UnreadableDocumentError(f"{path.name}: pass.json ist kein gültiges JSON") from None
            strings = self._strings(parts)
        if not isinstance(data, dict):
            raise UnreadableDocumentError(f"{path.name}: pass.json hat keinen Inhalt")
        lines = []
        for key, label in self.SIMPLE:
            if data.get(key):
                lines.append(f"{label}: {self._text(data[key], strings)}")
        if data.get("voided"):
            lines.append("Entwertet: ja")
        barcodes = ([data["barcode"]] if isinstance(data.get("barcode"), dict) else []) + \
            [b for b in data.get("barcodes", []) if isinstance(b, dict)]
        for message in dict.fromkeys(str(b["message"]) for b in barcodes if b.get("message")):
            lines.append(f"Barcode: {message}")
        for style in self.STYLES:
            if isinstance(data.get(style), dict):
                lines.append(f"Kartentyp: {style}")
                for group in self.GROUPS:
                    for field in data[style].get(group, []):
                        if isinstance(field, dict):
                            lines.append(self._field(field, strings))
                break
        builder = ExtractedTextBuilder(path.name)
        builder.text("\n".join(lines))
        return builder.build()

    def _field(self, field: dict, strings: dict[str, str]) -> str:
        label = self._text(field.get("label") or field.get("key") or "", strings)
        value = self._text(field.get("value", ""), strings)
        if field.get("currencyCode"):
            value = f"{value} {field['currencyCode']}"
        return f"{label}: {value}"

    @staticmethod
    def _text(value, strings: dict[str, str]) -> str:
        return strings.get(value, value) if isinstance(value, str) else str(value)

    def _strings(self, parts: ZipParts) -> dict[str, str]:
        for name in ("de.lproj/pass.strings", "en.lproj/pass.strings"):
            if parts.has(name):
                text = TextDecoding.decode(parts.read(name))
                return {self._unescape(k): self._unescape(v) for k, v in self.STRING.findall(text)}
        return {}

    @staticmethod
    def _unescape(text: str) -> str:
        return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), text)
