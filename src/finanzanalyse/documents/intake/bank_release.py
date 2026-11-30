"""Gunnar's explicit release of named bank documents for the API: [freigabe] bankunterlagen_sha256 in
regeln/archivquellen.toml (SourceRules.released_bank_files). A file whose sha256 stands there is
refused by no bank rule - whole bank folder, mixed bank folder, copy of a bank document or of a raw
file of the bank import, banking recognises it, it looks like a statement, BankRule's checks of
locally read types - and goes the normal way; nothing else changes for it (budget, limits, Beipack ...).

Only the content counts, never the name or the folder: a copy with the same bytes is released as
well, and a released file never makes its copies elsewhere "copies of a bank document". BankRule asks
this class at the one point where it decides a refusal (BankRule._decide); the hash of a file is
computed only when a rule would refuse it and the list is not empty (remembered per path, size and
mtime: a changed file is hashed again). A file that cannot be hashed is not released (fail closed)."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from ...core.file_hash import FileHash

log = logging.getLogger("finanzanalyse.documents.intake")


class BankRelease:
    LABEL = "von Gunnar freigegebene Bankunterlage"
    WHERE = "regeln/archivquellen.toml [freigabe] bankunterlagen_sha256"

    def __init__(self, released: tuple[str, ...] | frozenset[str] = ()):
        self._released = frozenset(s.lower() for s in released)
        self._hashes: dict[tuple[str, int, int], str] = {}

    def covers_sha(self, sha256: str | None) -> bool:
        return bool(sha256) and sha256.lower() in self._released

    def covers(self, path: Path | str) -> bool:
        """whether the file's content is on the list (False for an empty list without reading it)"""
        if not self._released:
            return False
        try:
            stat = os.stat(path)
            key = (os.path.normcase(os.path.abspath(path)), stat.st_size, stat.st_mtime_ns)
            if key not in self._hashes:
                self._hashes[key] = FileHash.sha256(Path(path))
        except OSError as e:
            log.info("%s: not hashed for the bank release (%s)", Path(path).name, e.strerror or type(e).__name__)
            return False
        return self._hashes[key] in self._released
