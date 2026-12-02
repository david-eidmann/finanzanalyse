"""Atomic file writes: write to temp_<name> in the target directory, flush it to disk, then
os.replace onto the final name. A reader (or a cloud sync client) never sees a half-written
file, and after a power failure the final name holds either the old or the complete new content."""
from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path
from typing import Iterator


class AtomicWriter:
    PREFIX = "temp_"
    CHUNK = 1 << 20
    REPLACE_ATTEMPTS = 8
    REPLACE_WAIT_SECONDS = 0.05

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.temp_path = self.path.with_name(self.PREFIX + self.path.name)

    @contextlib.contextmanager
    def temp_file(self) -> Iterator[Path]:
        """yields the temp path for a writer that needs a file name (SQLite, pyrage); on success
        the temp file is synced and replaces the target, on an exception it is removed"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._remove_temp()
        try:
            yield self.temp_path
            if not self.temp_path.exists():
                raise FileNotFoundError(f"{self.temp_path}: the writer produced no file")
            with open(self.temp_path, "rb+") as f:  # the writer may not have synced (pyrage)
                os.fsync(f.fileno())
            self._replace()
        except BaseException:
            self._remove_temp()
            raise

    def _replace(self) -> None:
        """os.replace with a few short retries: on Windows the target is briefly locked while another
        process reads it (a status query, a virus scanner, a sync client) and the replace is refused"""
        for attempt in range(self.REPLACE_ATTEMPTS):
            try:
                os.replace(self.temp_path, self.path)
                return
            except PermissionError:
                if attempt == self.REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(self.REPLACE_WAIT_SECONDS * (attempt + 1))

    def write_bytes(self, data: bytes) -> Path:
        with self.temp_file() as tmp:
            with open(tmp, "wb") as f:
                f.write(data)
        return self.path

    def write_text(self, text: str, encoding: str = "utf-8") -> Path:
        return self.write_bytes(text.encode(encoding))

    def copy_from(self, source: Path | str) -> Path:
        """byte copy of source onto the target, streamed"""
        with self.temp_file() as tmp:
            with open(source, "rb") as src, open(tmp, "wb") as dst:
                while chunk := src.read(self.CHUNK):
                    dst.write(chunk)
        return self.path

    def _remove_temp(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self.temp_path.unlink()
