"""The removal record daten/dokumente/entfernt.toml: every document Gunnar took out of the archive
('papierkram dokumente entfernen --ja'), one '[[entfernt]]' table each (RemovalEntry), oldest first.

It lives inside the archive folder on purpose: like the sidecars it is a file and the truth (no DB
table, nothing to rebuild), and the cloud backup mirrors daten/dokumente/ - so the record is backed up
with the archive. DocumentStore skips it (FILE_NAME) when it lists the year folders.

- entries(): [] when the file does not exist; an unreadable file is a DocumentsError - the intake
  then stops instead of letting removed files back in (fail closed);
- blocking(): SHA-256 -> the entry that keeps this content out of the archive (the intake asks it);
- blocked_mail_texts(): message key -> the blocking entry of a removed mail conversation ('dokumente
  mailtexte' keeps every conversation that shares a mail with it out - also when it grew since);
- add(): appends entries (an entry for the same id that still blocks is replaced - a second removal of
  the same content after an interrupted one); written through AtomicWriter and read back;
- readmit(ref): the way back - the entry stays as history, marked wieder_zugelassen_am/_von, and no
  longer blocks: the next intake run takes the file again.
Writers hold the archive run lock (ArchiveRunLock)."""
from __future__ import annotations

import datetime as dt
import tomllib
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ..archive.provenance import Provenance
from ...core.data_dir import DataDir
from ..documents_error import DocumentsError
from .removal_entry import RemovalEntry


class RemovalRecord:
    FILE_NAME = "entfernt.toml"
    VERSION = 1
    HEADER = ("# Vermerk der entfernten Dokumente - geschrieben von 'papierkram dokumente entfernen'.",
              "# Nicht von Hand ändern. Wieder zulassen: 'papierkram dokumente entfernen --wiederzulassen <id>'.")

    def __init__(self, data_dir: DataDir):
        self.path = data_dir.documents / self.FILE_NAME

    def entries(self) -> list[RemovalEntry]:
        if not self.path.is_file():
            return []
        return self._read(self.path)

    def _read(self, path: Path) -> list[RemovalEntry]:
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
            raise DocumentsError(f"{self.path}: Vermerk der entfernten Dokumente nicht lesbar ({e}) - "
                                 "nichts aufgenommen, bitte reparieren") from None
        if data.get("version") != self.VERSION:
            raise DocumentsError(f"{self.path}: version {data.get('version')!r} unbekannt (erwartet {self.VERSION})")
        unknown = set(data) - {"version", RemovalEntry.TABLE}
        if unknown:
            raise DocumentsError(f"{self.path}: unbekannte Schlüssel {', '.join(sorted(unknown))}")
        items = data.get(RemovalEntry.TABLE, [])
        return [RemovalEntry.of_table(item, f"{self.FILE_NAME} entfernt[{i + 1}]") for i, item in enumerate(items)]

    def blocking(self) -> dict[str, RemovalEntry]:
        """SHA-256 of the original -> its entry, for every entry that still blocks"""
        return {e.id: e for e in self.entries() if e.blocks}

    def blocked_mail_texts(self) -> dict[str, RemovalEntry]:
        """message key of every mail whose TEXT a blocking entry held (a mail provenance without attachment
        name: a conversation of 'dokumente mailtexte') -> that entry"""
        return {p.message_id: e for e in self.entries() if e.blocks for p in e.herkunft
                if p.art == Provenance.MAIL and not p.anhang and p.message_id}

    def add(self, new: list[RemovalEntry]) -> None:
        ids = {e.id for e in new}
        kept = [e for e in self.entries() if not (e.blocks and e.id in ids)]
        self._write(kept + list(new))

    def readmit(self, ref: str, when: dt.datetime, who: str) -> RemovalEntry:
        """the blocking entry whose id starts with ref (at least 8 hex characters) is marked re-admitted"""
        ref = ref.strip().lower()
        if len(ref) < 8:
            raise DocumentsError(f"Gunnar, {ref!r}: bitte die id mit mindestens 8 Zeichen nennen "
                                 "('papierkram dokumente entfernen --liste' zeigt sie)")
        entries = self.entries()
        hits = [i for i, e in enumerate(entries) if e.blocks and e.id.startswith(ref)]
        if not hits:
            raise DocumentsError(f"Gunnar, {ref!r} steht nicht (mehr) als entfernt im Vermerk - "
                                 "'papierkram dokumente entfernen --liste' zeigt ihn")
        if len(hits) > 1:
            raise DocumentsError(f"Gunnar, {ref!r} ist mehrdeutig: " + ", ".join(entries[i].short() for i in hits))
        entries[hits[0]] = entries[hits[0]].readmitted(when, who)
        self._write(entries)
        return entries[hits[0]]

    def _write(self, entries: list[RemovalEntry]) -> None:
        lines = [*self.HEADER, f"version = {self.VERSION}"]
        for entry in entries:
            lines += ["", *entry.to_lines()]
        text = "\n".join(lines) + "\n"
        with AtomicWriter(self.path).temp_file() as tmp:
            tmp.write_bytes(text.encode("utf-8"))
            if self._read(tmp) != entries:      # read back with the real reader before it replaces the old one
                raise DocumentsError(f"{self.path}: liest sich nach dem Schreiben anders zurück - nichts geändert")
