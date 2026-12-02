"""The exclusion record daten/dokumente/ausgeschlossen.toml: every source of the list 'nicht aufgenommen'
Gunnar never wants in the archive ('papierkram dokumente ausschliessen --ja'), one '[[ausgeschlossen]]'
table each (ExclusionEntry), oldest first.

It lives next to the removal record (entfernt.toml) inside the archive folder on purpose: a file and
the truth (no DB table, nothing to rebuild), and the cloud backup mirrors daten/dokumente/ - so it is
backed up with the archive. DocumentStore skips it (FILE_NAME) when it lists the year folders.

- entries(): [] when the file does not exist; an unreadable file is a DocumentsError - the intake then
  stops instead of letting excluded sources in (fail closed);
- blocking(): ExcludedSources of the entries that still block (the intake asks it);
- add(): appends entries (an entry for the same place that still blocks is replaced); written through
  AtomicWriter and read back;
- readmit(ref): the way back - the entry stays as history, marked wieder_zugelassen_am/_von, and no
  longer blocks.
Writers hold the archive run lock (ArchiveRunLock)."""
from __future__ import annotations

import datetime as dt
import tomllib
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ...core.data_dir import DataDir
from ..documents_error import DocumentsError
from .excluded_sources import ExcludedSources
from .exclusion_entry import ExclusionEntry


class ExclusionRecord:
    FILE_NAME = "ausgeschlossen.toml"
    VERSION = 1
    MIN_REF = 8
    HEADER = ("# Vermerk der ausgeschlossenen Quellen - geschrieben von 'papierkram dokumente ausschliessen'.",
              "# Nicht von Hand ändern. Wieder zulassen: 'papierkram dokumente ausschliessen --wiederzulassen <eintrag>'.")

    def __init__(self, data_dir: DataDir):
        self.path = data_dir.documents / self.FILE_NAME

    def entries(self) -> list[ExclusionEntry]:
        if not self.path.is_file():
            return []
        return self._read(self.path)

    def _read(self, path: Path) -> list[ExclusionEntry]:
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
            raise DocumentsError(f"{self.path}: Vermerk der ausgeschlossenen Quellen nicht lesbar ({e}) - "
                                 "nichts aufgenommen, bitte reparieren") from None
        if data.get("version") != self.VERSION:
            raise DocumentsError(f"{self.path}: version {data.get('version')!r} unbekannt (erwartet {self.VERSION})")
        unknown = set(data) - {"version", ExclusionEntry.TABLE}
        if unknown:
            raise DocumentsError(f"{self.path}: unbekannte Schlüssel {', '.join(sorted(unknown))}")
        items = data.get(ExclusionEntry.TABLE, [])
        return [ExclusionEntry.of_table(item, f"{self.FILE_NAME} ausgeschlossen[{i + 1}]")
                for i, item in enumerate(items)]

    def blocking(self) -> ExcludedSources:
        return ExcludedSources(self.entries())

    def add(self, new: list[ExclusionEntry]) -> None:
        keys = {e.schluessel for e in new}
        kept = [e for e in self.entries() if not (e.blocks and e.schluessel in keys)]
        self._write(kept + list(new))

    def readmit(self, ref: str, when: dt.datetime, who: str) -> ExclusionEntry:
        """the blocking entry whose handle (or content id) starts with ref (at least MIN_REF hex
        characters) is marked re-admitted"""
        ref = ref.strip().lower()
        if len(ref) < self.MIN_REF:
            raise DocumentsError(f"Gunnar, {ref!r}: bitte den Eintrag mit mindestens {self.MIN_REF} Zeichen nennen "
                                 "('papierkram dokumente ausschliessen --liste' zeigt ihn)")
        entries = self.entries()
        hits = [i for i, e in enumerate(entries) if e.blocks and e.matches(ref)]
        if not hits:
            raise DocumentsError(f"Gunnar, {ref!r} steht nicht (mehr) als ausgeschlossen im Vermerk - "
                                 "'papierkram dokumente ausschliessen --liste' zeigt ihn")
        if len(hits) > 1:
            raise DocumentsError(f"Gunnar, {ref!r} ist mehrdeutig: " + ", ".join(entries[i].short() for i in hits))
        entries[hits[0]] = entries[hits[0]].readmitted(when, who)
        self._write(entries)
        return entries[hits[0]]

    def _write(self, entries: list[ExclusionEntry]) -> None:
        lines = [*self.HEADER, f"version = {self.VERSION}"]
        for entry in entries:
            lines += ["", *entry.to_lines()]
        text = "\n".join(lines) + "\n"
        with AtomicWriter(self.path).temp_file() as tmp:
            tmp.write_bytes(text.encode("utf-8"))
            if self._read(tmp) != entries:      # read back with the real reader before it replaces the old one
                raise DocumentsError(f"{self.path}: liest sich nach dem Schreiben anders zurück - nichts geändert")
