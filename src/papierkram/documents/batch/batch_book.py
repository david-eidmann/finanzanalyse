"""The batch book: one JSON file (e.g. daten/scan/batch.json) that knows every batch this archive has open,
written through AtomicWriter the moment anything changes, read strictly (BatchError naming the file):

    {"version": 3,
     "naechste_nr": 4,                            # the running number of the next entry (never reused)
     "batches": [BatchEntry.to_dict(), ...],     # unklar (intended, maybe created) or laeuft
     "direkt": [subject, ...],                    # the next attempt for these subjects goes direct (refusal)
     "fehlschlaege": {subject: n},                # unbilled failures (errored/expired/canceled) per subject
     "erledigt": [batch id, ...],                 # fetched, lost or discarded (the last LIMIT)
     "fremd": [batch id, ...]}                    # batches of the account that are not ours (the last LIMIT)

A book of an older version (1: before the subject identity, 2: before the entry tag; only ever in test folders)
is a BatchError. A missing file is
an empty book; it is created only when there is something to remember. Not thread-safe by itself: BatchDesk
holds its lock around every use."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

from .batch_entry import BatchEntry
from .batch_error import BatchError
from .batch_json import BatchJson
from .batch_request import BatchRequest
from .batch_slot import BatchSlot
from .batch_snapshot import BatchSnapshot


class BatchBook:
    VERSION = 3
    LIMIT = 200
    KEYS = ("version", "naechste_nr", "batches", "direkt", "fehlschlaege", "erledigt", "fremd")

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._data: dict | None = None

    # --- reading --------------------------------------------------------------------------------------
    def entries(self) -> list[BatchEntry]:
        return list(self._book["batches"])

    @property
    def empty(self) -> bool:
        """nothing open, nothing to send direct, no failure remembered"""
        book = self._book
        return not (book["batches"] or book["direkt"] or book["fehlschlaege"])

    def pending(self, slot: BatchSlot) -> BatchEntry | None:
        """the open entry (unklar or laeuft) that holds a request for the slot's subject, None if none does"""
        cid = slot.key
        return next((e for e in self._book["batches"] if cid in e.requests), None)

    def find(self, ref: str) -> BatchEntry | None:
        """the open entry named 'B3', '3' or by its batch id"""
        ref = ref.strip()
        number = ref[1:] if ref[:1] in ("B", "b") else ref
        for entry in self._book["batches"]:
            if (entry.id and entry.id == ref) or (number.isdigit() and entry.nr == int(number)):
                return entry
        return None

    def is_direct(self, subject: str) -> bool:
        return subject in self._book["direkt"]

    def failures(self, subject: str) -> int:
        return self._book["fehlschlaege"].get(subject, 0)

    def known_ids(self) -> set[str]:
        """every batch id the book knows: running, fetched or foreign"""
        book = self._book
        return {e.id for e in book["batches"] if e.id} | set(book["erledigt"]) | set(book["fremd"])

    # --- changes (each saved at once) ---------------------------------------------------------------------
    def add_intent(self, stage: str, requests: list[BatchRequest], estimate_usd: Decimal,
                   submitted: dt.datetime | None = None) -> BatchEntry:
        """written BEFORE the create call: a crash in between leaves an 'unklar' entry, never a lost batch;
        submitted: the local time of the submit (now if not given). The parameters are not kept."""
        if not requests:
            raise ValueError("a batch needs requests")
        book = self._book
        entry = BatchEntry(nr=book["naechste_nr"], tag=BatchEntry.new_tag(), id="", status=BatchEntry.UNCLEAR,
                           stage=stage,
                           submitted=(submitted or dt.datetime.now()).isoformat(timespec="seconds"),
                           estimate_usd=Decimal(estimate_usd),
                           requests={r.key: BatchRequest(r.slot, r.name) for r in requests})
        book["naechste_nr"] += 1
        book["batches"].append(entry)
        self._save()
        return entry

    def confirm(self, entry: BatchEntry, snapshot: BatchSnapshot) -> None:
        """created (or found again after an unclear submit): id and status laeuft"""
        entry.id, entry.status = snapshot.id, BatchEntry.RUNNING
        entry.candidates = []
        self.update(entry, snapshot)

    def update(self, entry: BatchEntry, snapshot: BatchSnapshot) -> None:
        entry.expires_at = snapshot.expires_at or entry.expires_at
        entry.counts = dict(snapshot.counts)
        self._save()

    def note_candidates(self, entry: BatchEntry, ids: list[str]) -> None:
        """an unclear entry: the batches that may be it and still run"""
        entry.candidates = list(ids)
        self._save()

    def close(self, entry: BatchEntry) -> None:
        """fetched, lost or discarded: the entry goes, its id (if any) to 'erledigt'"""
        self._remove(entry)
        self._remember("erledigt", entry.id)
        self._save()

    def drop(self, entry: BatchEntry) -> None:
        """an intent whose batch never came to exist: its requests are free again"""
        self._remove(entry)
        self._save()

    def foreign(self, batch_id: str) -> None:
        self._remember("fremd", batch_id)
        self._save()

    def mark_direct(self, subject: str) -> None:
        if subject not in self._book["direkt"]:
            self._book["direkt"].append(subject)
            self._save()

    def clear(self, subject: str) -> None:
        """a success for the subject: neither its direct mark nor its failures are needed any more"""
        book = self._book
        if subject in book["direkt"] or subject in book["fehlschlaege"]:
            book["direkt"] = [s for s in book["direkt"] if s != subject]
            book["fehlschlaege"].pop(subject, None)
            self._save()

    def fail(self, subject: str) -> int:
        """one more unbilled failure of the subject; the new count"""
        failures = self._book["fehlschlaege"]
        failures[subject] = failures.get(subject, 0) + 1
        self._save()
        return failures[subject]

    # --- file -------------------------------------------------------------------------------------------
    def _remove(self, entry: BatchEntry) -> None:
        self._book["batches"] = [e for e in self._book["batches"] if e is not entry]

    def _remember(self, kind: str, batch_id: str) -> None:
        if batch_id and batch_id not in self._book[kind]:
            self._book[kind] = (self._book[kind] + [batch_id])[-self.LIMIT:]

    @property
    def _book(self) -> dict:
        if self._data is None:
            self._data = self._load()
        return self._data

    def _load(self) -> dict:
        if not self.path.exists():
            return {"naechste_nr": 1, "batches": [], "direkt": [], "fehlschlaege": {}, "erledigt": [], "fremd": []}
        where = str(self.path)
        raw = BatchJson.read(self.path)
        if raw.get("version") != self.VERSION:
            raise BatchError(f"{where}: altes oder unbekanntes Format (Version {raw.get('version')!r}, erwartet "
                             f"{self.VERSION})")
        data = BatchJson.fields(raw, self.KEYS, where)
        lists = ("batches", "direkt", "erledigt", "fremd")
        if not all(isinstance(data[k], list) for k in lists):
            raise BatchError(f"{where}: {', '.join(lists)} müssen Listen sein")
        if not all(isinstance(k, str) for k in data["direkt"] + data["erledigt"] + data["fremd"]):
            raise BatchError(f"{where}: direkt, erledigt und fremd müssen Texte enthalten")
        failures = data["fehlschlaege"]
        if not isinstance(failures, dict) or not all(isinstance(v, int) and not isinstance(v, bool)
                                                     for v in failures.values()):
            raise BatchError(f"{where}: fehlschlaege muss Zahlen je Gegenstand enthalten")
        entries = [BatchEntry.from_dict(e, f"{where} Batch {n}") for n, e in enumerate(data["batches"], 1)]
        following = data["naechste_nr"]
        if (isinstance(following, bool) or not isinstance(following, int)
                or any(e.nr >= following for e in entries)):
            raise BatchError(f"{where}: naechste_nr {following!r} passt nicht zu den Einträgen")
        return {"naechste_nr": following, "batches": entries, "direkt": list(data["direkt"]),
                "fehlschlaege": dict(failures), "erledigt": list(data["erledigt"]), "fremd": list(data["fremd"])}

    def _save(self) -> None:
        book = self._book
        BatchJson.write(self.path, {"version": self.VERSION, "naechste_nr": book["naechste_nr"],
                                    "batches": [e.to_dict() for e in book["batches"]],
                                    "direkt": book["direkt"], "fehlschlaege": book["fehlschlaege"],
                                    "erledigt": book["erledigt"], "fremd": book["fremd"]})
