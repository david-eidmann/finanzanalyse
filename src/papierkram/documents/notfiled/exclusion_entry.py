"""One entry of the exclusion record (daten/dokumente/ausgeschlossen.toml): a source place of the list
'nicht aufgenommen' Gunnar never wants in the archive ('papierkram dokumente ausschliessen --ja'), when,
by whom and why.

What keeps it out: its place key ('schluessel', NotFiledKey - a mail attachment, a file, a file of the
drop zone, a ZIP member, a scan) and, when the list knew the bytes, their SHA-256 ('id': the same
content at another place is left out as well). 'vorher_grund'/'vorher_text' are the row's reason
before the exclusion - the way back puts them on the list again. 'fundort' is the place as one line
(display only).

An entry with wieder_zugelassen_am is history only: the source may come in again.
to_lines / of_table are the one mapping to and from the TOML table '[[ausgeschlossen]]'."""
from __future__ import annotations

import dataclasses
import datetime as dt
import re
from dataclasses import dataclass

from ...core.errors import TomlValueError
from ...core.toml_writer import TomlWriter
from ..documents_error import DocumentsError
from .not_filed_key import NotFiledKey


@dataclass(frozen=True, kw_only=True)
class ExclusionEntry:
    TABLE = "ausgeschlossen"
    _SHA256 = re.compile(r"^[0-9a-f]{64}$")

    schluessel: str                             # the place key on the list (NotFiledKey)
    id: str = ""                                # SHA-256 of the bytes, '' when the list never read them
    name: str
    groesse: int | None = None
    fundort: str = ""                           # Provenance.line() of the place
    grund: str
    vorher_grund: str                           # the reason code on the list before (NotFiledReason)
    vorher_text: str = ""
    ausgeschlossen_am: dt.datetime
    ausgeschlossen_von: str
    wieder_zugelassen_am: dt.datetime | None = None
    wieder_zugelassen_von: str = ""

    @property
    def blocks(self) -> bool:
        """the intake leaves this source out (not re-admitted)"""
        return self.wieder_zugelassen_am is None

    @property
    def handle(self) -> str:
        """the entry's handle on the list (NotFiledKey.handle of its place)"""
        return NotFiledKey.handle(self.schluessel)

    def matches(self, ref: str) -> bool:
        """ref: a prefix of the handle or of the content id"""
        return self.handle.startswith(ref) or bool(self.id and self.id.startswith(ref))

    def readmitted(self, when: dt.datetime, who: str) -> "ExclusionEntry":
        return dataclasses.replace(self, wieder_zugelassen_am=when, wieder_zugelassen_von=who)

    def short(self) -> str:
        """'a3f9c2e1 Name (Fundort)' for lines"""
        return f"{self.handle[:8]} {self.name}" + (f" ({self.fundort})" if self.fundort else "")

    def text(self) -> str:
        """the reason text of the list and the intake: when, why, the way back"""
        return (f"von Gunnar ausgeschlossen am {self.ausgeschlossen_am:%d.%m.%Y}: {self.grund} - wieder zulassen: "
                f"'papierkram dokumente ausschliessen --wiederzulassen {self.handle[:8]}'")

    # --- TOML ----------------------------------------------------------------------------------------
    def to_lines(self) -> list[str]:
        data = {"schluessel": self.schluessel}
        if self.id:
            data["id"] = self.id
        data["name"] = self.name
        if self.groesse is not None:
            data["groesse"] = self.groesse
        data.update(fundort=self.fundort, grund=self.grund, vorher_grund=self.vorher_grund,
                    vorher_text=self.vorher_text, ausgeschlossen_am=self.ausgeschlossen_am,
                    ausgeschlossen_von=self.ausgeschlossen_von)
        if self.wieder_zugelassen_am is not None:
            data["wieder_zugelassen_am"] = self.wieder_zugelassen_am
            data["wieder_zugelassen_von"] = self.wieder_zugelassen_von
        try:
            body = TomlWriter.table(self.TABLE, data)
        except TomlValueError as e:
            raise DocumentsError(f"Ausschluss {self.name}: {e}") from None
        return [f"[[{self.TABLE}]]", *body[1:]]

    @classmethod
    def of_table(cls, item: dict, where: str) -> "ExclusionEntry":
        """one '[[ausgeschlossen]]' table as tomllib read it; DocumentsError naming where and the key"""
        unknown = set(item) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise DocumentsError(f"{where}: unbekannte Schlüssel {', '.join(sorted(unknown))}")
        content = cls._typed(item, "id", str, where, required=False) or ""
        if content and not cls._SHA256.match(content):
            raise DocumentsError(f"{where}.id: keine 64 kleinen Hex-Zeichen")
        size = cls._typed(item, "groesse", int, where, required=False)
        try:
            return cls(schluessel=cls._text(item, "schluessel", where), id=content,
                       name=cls._text(item, "name", where), groesse=size,
                       fundort=cls._typed(item, "fundort", str, where, required=False) or "",
                       grund=cls._text(item, "grund", where), vorher_grund=cls._text(item, "vorher_grund", where),
                       vorher_text=cls._typed(item, "vorher_text", str, where, required=False) or "",
                       ausgeschlossen_am=cls._typed(item, "ausgeschlossen_am", dt.datetime, where),
                       ausgeschlossen_von=cls._text(item, "ausgeschlossen_von", where),
                       wieder_zugelassen_am=cls._typed(item, "wieder_zugelassen_am", dt.datetime, where,
                                                       required=False),
                       wieder_zugelassen_von=cls._typed(item, "wieder_zugelassen_von", str, where,
                                                        required=False) or "")
        except (TypeError, ValueError) as e:
            raise DocumentsError(f"{where}: {e}") from None

    @classmethod
    def _text(cls, item: dict, key: str, where: str) -> str:
        value = cls._typed(item, key, str, where)
        if not value:
            raise DocumentsError(f"{where}.{key} ist leer")
        return value

    @staticmethod
    def _typed(item: dict, key: str, kind: type, where: str, required: bool = True):
        if key not in item:
            if required:
                raise DocumentsError(f"{where}.{key} fehlt")
            return None
        value = item[key]
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise DocumentsError(f"{where}.{key}: {type(value).__name__} statt {kind.__name__}")
        return value
