"""The ledger of every paid call of the scan pipeline: scan/kosten.jsonl, one JSON object per line
{zeit, stufe, modell, schluessel, usd, usage}. Appended on the main thread the moment an answer arrived
(through AtomicWriter: the whole file is rewritten, so a reader never sees half a line). totals(): calls and
USD per (stage, model)."""
from __future__ import annotations

import datetime as dt
import json
import threading
from decimal import Decimal, InvalidOperation

from ...core.atomic_writer import AtomicWriter
from .scan_error import ScanError
from .scan_paths import ScanPaths


class ScanLedger:
    _lock = threading.Lock()

    def __init__(self, paths: ScanPaths):
        self.path = paths.ledger

    def append(self, stage: str, model: str, key: str, usd: str | Decimal | None, usage: dict | None = None,
               when: str | None = None) -> None:
        entry = {"zeit": when or dt.datetime.now().isoformat(timespec="seconds"), "stufe": stage, "modell": model,
                 "schluessel": key, "usd": "" if usd is None else str(usd), "usage": dict(usage or {})}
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

    @classmethod
    def usd_of(cls, entry: dict) -> Decimal:
        return cls._usd(entry.get("usd"))

    @staticmethod
    def _usd(value) -> Decimal:
        try:
            return Decimal(str(value)) if value not in (None, "") else Decimal(0)
        except InvalidOperation:
            return Decimal(0)
