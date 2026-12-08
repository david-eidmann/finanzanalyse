"""The drafts book: one JSON file (daten/mail_entwuerfe/buch.json), written through AtomicWriter the moment
anything changes, read strictly (DraftError naming the file):

    {"version": 1,
     "naechste_nr": 4,                     # running number of the next draft (never reused)
     "entwuerfe": [DraftEntry.to_dict(), ...]}

A missing file is an empty book; it is created with the first draft."""
from __future__ import annotations

import json
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from .draft_entry import DraftEntry
from .draft_error import DraftError
from .draft_status import DraftStatus
from .draft_text import DraftText


class DraftBook:
    VERSION = 1

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._next_nr = 1
        self._entries: list[DraftEntry] = []
        self._loaded = False

    # --- reading --------------------------------------------------------------------------------------
    def entries(self) -> list[DraftEntry]:
        self._load()
        return list(self._entries)

    @property
    def next_nr(self) -> int:
        self._load()
        return self._next_nr

    def get(self, nr: int | None = None) -> DraftEntry:
        """entry nr, or the last one for None"""
        entries = self.entries()
        if not entries:
            raise DraftError(f"Noch kein Entwurf im Buch ({self.path}) - zuerst 'papierkram mail entwurf speichern'")
        if nr is None:
            return entries[-1]
        for entry in entries:
            if entry.nr == nr:
                return entry
        raise DraftError(f"Entwurf Nr. {nr} gibt es im Buch nicht (vorhanden: {entries[0].nr} bis {entries[-1].nr})")

    def latest_with_subject(self, account: str, subject: str) -> DraftEntry | None:
        key = DraftText.subject_key(subject)
        matching = [e for e in self.entries() if e.account == account and DraftText.subject_key(e.subject) == key]
        return matching[-1] if matching else None

    def successor(self, entry: DraftEntry) -> DraftEntry | None:
        """the next draft to the same account and subject (it takes over from entry: drafts saved after it
        belong to the successor)"""
        key = DraftText.subject_key(entry.subject)
        later = [e for e in self.entries() if e.nr > entry.nr and e.account == entry.account
                 and DraftText.subject_key(e.subject) == key]
        return later[0] if later else None

    def message_keys(self) -> set[str]:
        return {e.message_key for e in self.entries()}

    # --- changes (each saved at once) ---------------------------------------------------------------------
    def add(self, entry: DraftEntry) -> None:
        self._load()
        if entry.nr != self._next_nr:
            raise DraftError(f"Entwurf Nr. {entry.nr} passt nicht zum Buch (nächste Nr. {self._next_nr}) - "
                             "lief gleichzeitig ein zweites 'mail entwurf speichern'?")
        self._entries.append(entry)
        self._next_nr += 1
        self._save()

    def set_status(self, nr: int, status: DraftStatus) -> DraftEntry:
        self._load()
        for i, entry in enumerate(self._entries):
            if entry.nr == nr:
                self._entries[i] = entry.with_status(status)
                self._save()
                return self._entries[i]
        raise DraftError(f"Entwurf Nr. {nr} gibt es im Buch nicht")

    # --- file -----------------------------------------------------------------------------------------------
    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("version") != self.VERSION:
                raise DraftError(f"{self.path}: Version {data.get('version')!r}, erwartet {self.VERSION}")
            self._next_nr = int(data["naechste_nr"])
            self._entries = [DraftEntry.from_dict(e) for e in data["entwuerfe"]]
        except DraftError:
            raise
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise DraftError(f"{self.path} ist kein gültiges Entwurfsbuch ({type(e).__name__}: {e})") from None

    def _save(self) -> None:
        data = {"version": self.VERSION, "naechste_nr": self._next_nr,
                "entwuerfe": [e.to_dict() for e in self._entries]}
        AtomicWriter(self.path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
