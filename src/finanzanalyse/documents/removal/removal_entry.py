"""One entry of the removal record (daten/dokumente/entfernt.toml): which document Gunnar took out of the
archive, when, by whom and why - with what is needed to recognise it again (the SHA-256 of the
original, 'id', and of its sidecar, 'begleitdatei': both blobs stay in the cloud backup) and what it
was (title, sender, date, Akten, provenance, a version link, the booking links that were dropped).

An entry with wieder_zugelassen_am is history only: the file may come into the archive again.
to_lines / of_table are the one mapping to and from the TOML table '[[entfernt]]'."""
from __future__ import annotations

import dataclasses
import datetime as dt
import re
from dataclasses import dataclass

from ...core.errors import TomlValueError
from ...core.toml_writer import TomlWriter
from ..archive.provenance import Provenance
from ..documents_error import DocumentsError


@dataclass(frozen=True, kw_only=True)
class RemovalEntry:
    TABLE = "entfernt"
    _SHA256 = re.compile(r"^[0-9a-f]{64}$")
    _LINK_KEYS = ("datei", "buchung", "verknuepft_von", "abgelehnt", "notiz")

    id: str                                     # SHA-256 of the original
    begleitdatei: str                           # SHA-256 of the sidecar as it was removed
    datei: str                                  # 'dokumente/<jahr>/<datei>'
    original: str                               # the name as delivered
    titel: str
    absender: str
    datum: dt.date | None
    eingang: dt.date
    grund: str
    entfernt_am: dt.datetime
    entfernt_von: str
    akten: tuple[str, ...] = ()
    fassung_von: str = ""                       # it was a version of this main document
    herkunft: tuple[Provenance, ...] = ()
    buchungen: tuple[dict, ...] = ()            # dropped document_link rows (keys _LINK_KEYS)
    wieder_zugelassen_am: dt.datetime | None = None
    wieder_zugelassen_von: str = ""

    @property
    def blocks(self) -> bool:
        """the intake leaves this content out (not re-admitted)"""
        return self.wieder_zugelassen_am is None

    def readmitted(self, when: dt.datetime, who: str) -> "RemovalEntry":
        return dataclasses.replace(self, wieder_zugelassen_am=when, wieder_zugelassen_von=who)

    def short(self) -> str:
        """'a3f9c2e1 Titel (Absender)' for lines"""
        what = self.titel or self.original
        return f"{self.id[:8]} {what}" + (f" ({self.absender})" if self.absender else "")

    # --- TOML ----------------------------------------------------------------------------------------
    def to_lines(self) -> list[str]:
        data = {"id": self.id, "begleitdatei": self.begleitdatei, "datei": self.datei, "original": self.original,
                "titel": self.titel, "absender": self.absender}
        if self.datum is not None:
            data["datum"] = self.datum
        data.update(eingang=self.eingang, grund=self.grund, entfernt_am=self.entfernt_am,
                    entfernt_von=self.entfernt_von, akten=list(self.akten))
        if self.fassung_von:
            data["fassung_von"] = self.fassung_von
        if self.wieder_zugelassen_am is not None:
            data["wieder_zugelassen_am"] = self.wieder_zugelassen_am
            data["wieder_zugelassen_von"] = self.wieder_zugelassen_von
        if self.herkunft:
            data["herkunft"] = [self._provenance_table(p) for p in self.herkunft]
        if self.buchungen:
            data["buchungen"] = [{k: link[k] for k in self._LINK_KEYS if link.get(k) is not None}
                                 for link in self.buchungen]
        try:
            body = TomlWriter.table(self.TABLE, data)
        except TomlValueError as e:
            raise DocumentsError(f"Vermerk zu {self.id[:8]}: {e}") from None
        return [f"[[{self.TABLE}]]", *body[1:]]

    @staticmethod
    def _provenance_table(p: Provenance) -> dict:
        table = {"art": p.art}
        for key in p.keys():
            value = getattr(p, key)
            if value is not None and value != "":
                table[key] = value
        return table

    @classmethod
    def of_table(cls, item: dict, where: str) -> "RemovalEntry":
        """one '[[entfernt]]' table as tomllib read it; DocumentsError naming where and the key"""
        try:
            entry = cls(
                id=cls._sha(item, "id", where), begleitdatei=cls._sha(item, "begleitdatei", where),
                datei=cls._text(item, "datei", where), original=cls._text(item, "original", where),
                titel=cls._text(item, "titel", where), absender=cls._text(item, "absender", where),
                datum=cls._typed(item, "datum", dt.date, where, required=False),
                eingang=cls._typed(item, "eingang", dt.date, where),
                grund=cls._text(item, "grund", where),
                entfernt_am=cls._typed(item, "entfernt_am", dt.datetime, where),
                entfernt_von=cls._text(item, "entfernt_von", where),
                akten=tuple(cls._typed(item, "akten", list, where, required=False) or ()),
                fassung_von=item.get("fassung_von", ""),
                herkunft=tuple(cls._provenance(p, f"{where}.herkunft[{i + 1}]")
                               for i, p in enumerate(item.get("herkunft", []))),
                buchungen=tuple(dict(b) for b in item.get("buchungen", [])),
                wieder_zugelassen_am=cls._typed(item, "wieder_zugelassen_am", dt.datetime, where, required=False),
                wieder_zugelassen_von=item.get("wieder_zugelassen_von", ""))
        except (TypeError, ValueError) as e:
            raise DocumentsError(f"{where}: {e}") from None
        return entry

    @staticmethod
    def _provenance(table: dict, where: str) -> Provenance:
        values = dict(table)
        art = values.pop("art", None)
        try:
            return Provenance(art, **values)
        except TypeError as e:
            raise DocumentsError(f"{where}: {e}") from None

    @classmethod
    def _sha(cls, item: dict, key: str, where: str) -> str:
        value = cls._text(item, key, where)
        if not cls._SHA256.match(value):
            raise DocumentsError(f"{where}.{key}: keine 64 kleinen Hex-Zeichen")
        return value

    @classmethod
    def _text(cls, item: dict, key: str, where: str) -> str:
        return cls._typed(item, key, str, where)

    @staticmethod
    def _typed(item: dict, key: str, kind: type, where: str, required: bool = True):
        if key not in item:
            if required:
                raise DocumentsError(f"{where}.{key} fehlt")
            return None
        value = item[key]
        wrong = not isinstance(value, kind) or (kind is dt.date and isinstance(value, dt.datetime))
        if wrong:
            raise DocumentsError(f"{where}.{key}: {type(value).__name__} statt {kind.__name__}")
        return value
