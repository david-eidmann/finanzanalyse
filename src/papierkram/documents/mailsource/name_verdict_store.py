"""The remembered answers of the name classification (NameClassification): <data dir>/namen_einordnung.json,
written through AtomicWriter, read once per run. One entry per conversation content:

    key = sha256 of the rendered conversation file (ConversationFile.render - every mail complete)
          plus the name list as it decides (PrivateNames.signature)
    {"einordnung": "familie|nicht_familie|unklar", "vorname": "...", "kosten_usd": "0.0021", "am": "2026-11-30"}

So a re-run and the preview after a run do not ask again; a grown conversation (new bytes) or another
name list asks again. A failed call is not remembered (the next run asks again). No excerpt and no
mail text is stored - only the verdict, the listed first name and the cost (the sum is the cost of all
classifications so far: total_usd). An unreadable file is a MailSourceError (fail closed: nothing is
decided without it)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ...core.data_dir import DataDir
from .mail_source_error import MailSourceError


class NameVerdictStore:
    FILE_NAME = "namen_einordnung.json"

    def __init__(self, data_dir: DataDir | Path):
        # a Path has a .root too (the drive root): only a DataDir's root is the data dir
        root = data_dir.root if isinstance(data_dir, DataDir) else Path(data_dir)
        self.path = root / self.FILE_NAME
        self._entries: dict[str, dict] | None = None

    @staticmethod
    def key(rendered: bytes, signature: str) -> str:
        return hashlib.sha256(rendered + b"\0" + signature.encode("utf-8")).hexdigest()

    def get(self, key: str) -> tuple[str, str] | None:
        """(einordnung, vorname) or None"""
        entry = self._load().get(key)
        return (entry["einordnung"], entry.get("vorname", "")) if entry else None

    def put(self, key: str, verdict: str, first_name: str, cost: Decimal | None) -> None:
        entries = self._load()
        entries[key] = {"einordnung": verdict, "vorname": first_name,
                        "kosten_usd": str(cost) if cost is not None else None, "am": dt.date.today().isoformat()}
        AtomicWriter(self.path).write_text(json.dumps(entries, ensure_ascii=False, indent=1, sort_keys=True))

    def total_usd(self) -> Decimal:
        return sum((Decimal(e["kosten_usd"]) for e in self._load().values() if e.get("kosten_usd")), Decimal(0))

    def _load(self) -> dict[str, dict]:
        if self._entries is None:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
                raise MailSourceError(f"{self.path}: nicht lesbar ({type(e).__name__}) - Datei prüfen oder "
                                      "löschen (dann wird neu eingeordnet)") from None
            if not isinstance(data, dict):
                raise MailSourceError(f"{self.path}: kein gültiger Inhalt - Datei löschen (dann wird neu eingeordnet)")
            self._entries = data
        return self._entries
