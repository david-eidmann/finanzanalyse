"""The ledger of every paid call of the scan pipeline: scan/kosten.jsonl, one JSON object per line
{zeit, stufe, modell, schluessel, usd, usage}, plus "batch": true for a call answered through the Message
Batches API (usage carries the mark too; usd is then the batch price of the real tokens; older lines stay
valid). Appended on the main thread the moment an answer arrived (through AtomicWriter: the whole file is
rewritten, so a reader never sees half a line). totals(): calls and USD per (stage, model); direct_total() /
batch_total(): the USD of lines paid directly / through batches (the budget of 'scan lauf' counts the direct
ones of its own run - batch answers were counted when they were submitted). A batch line is written when the
answer is FETCHED (ScanBatch), with "batch_id" and "anfrage" (the request key); booked(batch_id) names
the requests that have one, so fetching again after a broken-off fetch writes no second line."""
from __future__ import annotations

import datetime as dt
import json
import threading
from decimal import Decimal, InvalidOperation

from ...core.atomic_writer import AtomicWriter
from .scan_error import ScanError
from .scan_paths import ScanPaths


class ScanLedger:
    BATCH = "batch"
    _lock = threading.Lock()

    def __init__(self, paths: ScanPaths):
        self.path = paths.ledger

    def append(self, stage: str, model: str, key: str, usd: str | Decimal | None, usage: dict | None = None,
               when: str | None = None, batch_id: str = "", request: str = "") -> None:
        """batch_id / request: the batch and custom_id of a fetched batch answer (written with the line)"""
        entry = {"zeit": when or dt.datetime.now().isoformat(timespec="seconds"), "stufe": stage, "modell": model,
                 "schluessel": key, "usd": "" if usd is None else str(usd), "usage": dict(usage or {})}
        if (usage or {}).get(self.BATCH):
            entry[self.BATCH] = True
        if batch_id:
            entry["batch_id"], entry["anfrage"] = batch_id, request
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
        with self._lock:
            old = self.path.read_bytes() if self.path.exists() else b""
            if old and not old.endswith(b"\n"):
                old += b"\n"
            AtomicWriter(self.path).write_bytes(old + line.encode("utf-8"))

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        result = []
        for n, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except ValueError as e:
                raise ScanError(f"{self.path} Zeile {n}: kein JSON ({e})") from None
            if not isinstance(entry, dict):
                raise ScanError(f"{self.path} Zeile {n}: kein JSON-Objekt")
            result.append(entry)
        return result

    def totals(self) -> dict[tuple[str, str], tuple[int, Decimal]]:
        """(stage, model) -> (calls, usd)"""
        sums: dict[tuple[str, str], tuple[int, Decimal]] = {}
        for entry in self.entries():
            key = (str(entry.get("stufe", "")), str(entry.get("modell", "")))
            calls, usd = sums.get(key, (0, Decimal(0)))
            sums[key] = (calls + 1, usd + self.usd_of(entry))
        return sums

    def total(self) -> Decimal:
        return sum((usd for _, usd in self.totals().values()), Decimal(0))

    def booked(self, batch_id: str) -> set[str]:
        """the requests (anfrage) of this batch that already have a line - read once per batch"""
        return {str(e.get("anfrage")) for e in self.entries() if e.get("batch_id") == batch_id}

    @classmethod
    def is_batch(cls, entry: dict) -> bool:
        return bool(entry.get(cls.BATCH))

    @classmethod
    def direct_total(cls, entries) -> Decimal:
        """USD of the lines paid directly (without the batch mark)"""
        return sum((cls.usd_of(e) for e in entries if not cls.is_batch(e)), Decimal(0))

    @classmethod
    def batch_total(cls, entries) -> tuple[int, Decimal]:
        """(calls, USD) of the lines paid through batches"""
        lines = [e for e in entries if cls.is_batch(e)]
        return len(lines), sum((cls.usd_of(e) for e in lines), Decimal(0))

    @classmethod
    def usd_of(cls, entry: dict) -> Decimal:
        return cls._usd(entry.get("usd"))

    @staticmethod
    def _usd(value) -> Decimal:
        try:
            return Decimal(str(value)) if value not in (None, "") else Decimal(0)
        except InvalidOperation:
            return Decimal(0)
