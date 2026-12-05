"""The batch inbox: the fetched results, one file per request <directory>/<key>.json (AtomicWriter, JSON),
kept until the stage that asked for it confirmed the answer as stored (BatchDesk.done/flush) or the stage ended
without needing it (BatchDesk.settle) - so a paid answer survives a hard crash between evaluating and storing.
The file holds the answer (a transcript, like the page cache):

    {"anfrage": key, "batch": id, "lauf_stufe": run stage of the entry, "gegenstand": subject,
     "passt": compat, "stufe": ledger stage, "schluessel": ledger key, "name": ...,
     "art": "succeeded|errored|canceled|expired", "nachricht": {...} | null, "fehler": "", "abgeholt": iso}

Read strictly (BatchError naming the file). A key must be valid (no path tricks)."""
from __future__ import annotations

import contextlib
import datetime as dt
import re
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from .batch_error import BatchError
from .batch_json import BatchJson
from .batch_outcome import BatchOutcome
from .batch_request import BatchRequest


class BatchInbox:
    KEYS = ("anfrage", "batch", "lauf_stufe", "gegenstand", "passt", "stufe", "schluessel", "name", "art",
            "nachricht", "fehler", "abgeholt")
    VALID_KEY = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
    SUFFIX = ".json"

    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def put(self, request: BatchRequest, outcome: BatchOutcome, batch_id: str, run_stage: str,
            when: dt.datetime | None = None) -> Path:
        """written again when the same result is fetched again (idempotent); when: the time of fetching"""
        slot = request.slot
        return BatchJson.write(self._file(request.key), {
            "anfrage": request.key, "batch": batch_id, "lauf_stufe": run_stage, "gegenstand": slot.subject,
            "passt": slot.compat, "stufe": slot.stage, "schluessel": slot.ledger_key, "name": request.name,
            "art": outcome.kind, "nachricht": outcome.message, "fehler": outcome.error,
            "abgeholt": (when or dt.datetime.now()).isoformat(timespec="seconds")})

    def get(self, custom_id: str) -> dict | None:
        file = self._file(custom_id)
        if not file.exists():
            return None
        data = BatchJson.fields(BatchJson.read(file), self.KEYS, str(file))
        if data["anfrage"] != custom_id or data["art"] not in BatchOutcome.KINDS:
            raise BatchError(f"{file}: Anfrage {data['anfrage']!r} oder Art {data['art']!r} passt nicht")
        if (data["art"] == BatchOutcome.SUCCEEDED) != isinstance(data["nachricht"], dict):
            raise BatchError(f"{file}: Art {data['art']!r} und Nachricht passen nicht zusammen")
        return data

    def remove(self, custom_id: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._file(custom_id).unlink()

    def keys(self) -> list[str]:
        if not self.directory.is_dir():
            return []
        return sorted(f.stem for f in self.directory.glob("*" + self.SUFFIX)
                      if not f.name.startswith(AtomicWriter.PREFIX) and self.VALID_KEY.match(f.stem))

    def _file(self, custom_id: str) -> Path:
        if not isinstance(custom_id, str) or not self.VALID_KEY.match(custom_id):
            raise BatchError(f"{self.directory}: ungültiger Anfrage-Schlüssel {custom_id!r}")
        return self.directory / (custom_id + self.SUFFIX)
