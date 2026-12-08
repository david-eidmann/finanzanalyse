"""The index of a person's signature folder, daten/karten/unterschriften/<kuerzel>/index.toml: one [[variante]] per
image <nr>.png with nr, stift, herkunft, breite, hoehe, angelegt, unsicher. Read strictly (a fault names the file),
written atomically."""
from __future__ import annotations

import datetime
import tomllib
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ...core.toml_writer import TomlWriter
from .signature_error import SignatureError
from .signature_variant import SignatureVariant


class SignatureIndex:
    FILE_NAME = "index.toml"
    HEADER = "# Unterschriften (papierkram karten unterschrift, docs/karten.md) - nie in git"

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.path = self.folder / self.FILE_NAME

    def read(self) -> list[SignatureVariant]:
        if not self.path.is_file():
            return []
        try:
            raw = tomllib.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
            raise SignatureError(f"{self.path}: lässt sich nicht lesen ({e})") from None
        variants = []
        for i, entry in enumerate(raw.get("variante", []), start=1):
            try:
                variant = SignatureVariant(
                    number=self._int(entry["nr"]), pen=str(entry["stift"]), origin=str(entry.get("herkunft", "")),
                    width=self._int(entry["breite"]), height=self._int(entry["hoehe"]), added=entry["angelegt"],
                    unsure=bool(entry.get("unsicher", False)))
            except (KeyError, TypeError, ValueError) as e:
                raise SignatureError(f"{self.path}, Variante {i}: unvollständig oder falsch ({e})") from None
            if variant.pen not in SignatureVariant.PENS or not isinstance(variant.added, datetime.date):
                raise SignatureError(f"{self.path}, Variante {i}: stift {variant.pen!r} oder angelegt ungültig")
            variants.append(variant)
        return sorted(variants, key=lambda v: v.number)

    def write(self, variants: list[SignatureVariant]) -> None:
        lines = [self.HEADER]
        for v in sorted(variants, key=lambda v: v.number):
            lines += ["", "[[variante]]", f"nr = {v.number}", f"stift = {TomlWriter.string(v.pen)}",
                      f"herkunft = {TomlWriter.string(v.origin)}", f"breite = {v.width}", f"hoehe = {v.height}",
                      f"angelegt = {v.added.isoformat()}", f"unsicher = {TomlWriter.value(v.unsure)}"]
        AtomicWriter(self.path).write_text("\n".join(lines) + "\n")

    @staticmethod
    def _int(value) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{value!r} ist keine ganze Zahl")
        return value
