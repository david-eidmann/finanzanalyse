"""The own folder of one archive run below a parent folder of the data dir: <runs>/<run>/, where <run>
is lauf-<host>-<pid>-<time>-<random> - every run (also a --dry-run, also a second one in the same
process) has its own, so no run ever empties or removes the folder of another.

Used as a context manager: entering creates the run's folder; folders of earlier runs of this
machine whose process is no longer running (ProcessProbe) are left-overs of a crash and removed;
anything else below <runs>/ (a living run's folder, another machine's, a name not of this form) is
not touched. Leaving removes the run's folder in every case (success, preview, failure, any
exception, Ctrl+C), then <runs>/ when empty (it belongs to the command), then each folder between
<runs>/ and `keep` that this run created, when empty.

Windows: a file that carries the read-only attribute is made writable and removed (the folder holds
copies only). A folder that cannot be removed (a file in it still open) is logged as left over, never
raised: the run's own result (or its first error) stands, and the next run removes the left-over
(its process is gone). <runs>/ itself must be an ordinary folder (no
link, no junction): anything else stops the run before a byte is written.

The same pattern as MailStaging (documents/mailsource); see the notes of the ZIP package for moving
MailStaging onto this class."""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import secrets
import shutil
import socket
import stat
from pathlib import Path

from .intake_error import IntakeError
from .process_probe import ProcessProbe

log = logging.getLogger("finanzanalyse.documents.intake")


class ArchiveRunFolder:
    _RUN = re.compile(r"lauf-(?P<host>[A-Za-z0-9_]+)-(?P<pid>\d+)-\d{14}-[0-9a-f]{8}")

    def __init__(self, runs: Path, keep: Path):
        """runs: the command's folder of run folders; keep: the folder above it that always stays
        (the data dir)"""
        self.runs = Path(runs)
        self.keep = Path(keep)
        self.path = self.runs / self._run_name()
        self._created: list[Path] = []          # folders above runs/ this run created, deepest first

    @classmethod
    def _host(cls) -> str:
        return re.sub(r"[^A-Za-z0-9_]", "_", socket.gethostname()) or "host"

    @classmethod
    def _run_name(cls) -> str:
        return f"lauf-{cls._host()}-{os.getpid()}-{dt.datetime.now():%Y%m%d%H%M%S}-{secrets.token_hex(4)}"

    def __enter__(self) -> "ArchiveRunFolder":
        self._created = [f for f in self.runs.parents if f != self.keep and self.keep in f.parents
                         and not f.exists()]
        self._check_folder(self.runs)
        self._remove_crashed_runs()
        for attempt in range(3):            # another run may remove the empty runs/ meanwhile
            try:
                self.path.mkdir(parents=True)
                return self
            except FileNotFoundError:
                if attempt == 2:
                    raise IntakeError(f"Zwischenordner {self.path} nicht angelegt - später erneut starten") from None
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self.remove(self.path)
        except (IntakeError, OSError) as e:     # the run's result stands; the next run removes the left-over
            log.warning("run folder left over, removed by the next run (%s)%s", e,
                        f" while handling {exc_type.__name__}" if exc_type else "")
            return
        for folder in (self.runs, *self._created):
            try:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:                    # another run just put its folder there: it stays
                return

    def _remove_crashed_runs(self) -> None:
        if not self.runs.is_dir():
            return
        for folder in sorted(self.runs.iterdir()):
            match = self._RUN.fullmatch(folder.name)
            if match is None or match["host"] != self._host() or ProcessProbe.alive(int(match["pid"])):
                continue
            try:
                self.remove(folder)
            except IntakeError as e:          # a left-over that cannot go now does not block this run
                log.warning("left-over run folder kept: %s", e)
                continue
            log.warning("left-over run folder of a crashed run removed: %s", folder.name)

    @staticmethod
    def _check_folder(folder: Path) -> None:
        if folder.is_symlink() or folder.is_junction() or (folder.exists() and not folder.is_dir()):
            raise IntakeError(f"{folder}: ist kein gewöhnlicher Ordner - nicht angefasst, bitte prüfen")

    def remove(self, folder: Path) -> None:
        """removes a folder below this run's folder (or a left-over run folder) with everything in it"""
        self._check_folder(folder)
        if not folder.exists():
            return
        try:
            shutil.rmtree(folder, onexc=self._writable_again)
        except OSError as e:
            raise IntakeError(f"Zwischenordner {folder} nicht gelöscht ({e.strerror or e}) - eine Datei darin ist "
                              "noch offen? Später erneut starten") from None
        log.info("removed run folder %s", folder)

    @staticmethod
    def _writable_again(function, path, error) -> None:
        """rmtree's error hook: a read-only file (Windows attribute) is made writable and removed once
        more; anything else is raised"""
        if not isinstance(error, PermissionError) or not os.path.lexists(path):
            raise error
        os.chmod(path, stat.S_IWRITE)
        function(path)
