"""The run lock of the archive-writing bulk runs (intake, uebernehmen, akten add, mails - every real
Intake.run, and 'dokumente mails' before its staging): one such run per data directory at a time.

The lock is the file <data dir>/archivlauf.lock, created exclusively (O_CREAT | O_EXCL - the
operating system decides who wins), holding JSON {pid, host, command, since}. A second run stops
with ArchiveRunBusyError naming the holder. A lock of a dead process of this machine (ProcessProbe)
is stale: it is moved aside, checked to still be the one that was read (another run may have
taken it over in between) and deleted, then the lock is taken. A lock of another machine or one
that cannot be read is never taken away - the message says which file to delete when no run is
active.

Re-entrant per process: 'dokumente mails' holds it and its Intake.run takes it again (a counter,
the file is deleted when the outermost holder leaves). A dry run writes nothing to the archive (its
staging folder is its own, MailStaging); it takes the lock only for the moment it refreshes the list
'nicht aufgenommen' (NotFiledRun) - busy: that refresh is skipped and said.

The file is written directly, not through AtomicWriter: its exclusive creation is the lock itself."""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import socket
import sys
import threading
from pathlib import Path

from ...core.data_dir import DataDir
from .archive_run_busy_error import ArchiveRunBusyError
from .intake_error import IntakeError
from .process_probe import ProcessProbe

log = logging.getLogger("papierkram.documents.intake")


class ArchiveRunLock:
    NAME = "archivlauf.lock"
    _held: dict[Path, int] = {}           # lock path -> depth, of this process
    _guard = threading.Lock()

    def __init__(self, data_dir: DataDir, command: str | None = None):
        self.path = data_dir.root / self.NAME
        self.command = command or self.command_of_process()

    @staticmethod
    def command_of_process() -> str:
        words = []
        for arg in sys.argv[1:]:
            if arg.startswith("-") or len(words) == 2:
                break
            words.append(arg)
        return " ".join(["papierkram", *words])

    def __enter__(self) -> "ArchiveRunLock":
        with self._guard:
            depth = self._held.get(self.path, 0)
            if depth == 0:
                self._acquire()
            self._held[self.path] = depth + 1
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        with self._guard:
            depth = self._held.get(self.path, 0) - 1
            if depth > 0:
                self._held[self.path] = depth
                return
            self._held.pop(self.path, None)
            self._release()

    # --- read-only look ------------------------------------------------------------------------------
    @classmethod
    def holder(cls, data_dir: DataDir) -> str | None:
        """German description of the run holding the lock of 'data_dir' when it is live (also one of another
        machine or an unreadable lock - their liveness cannot be judged, so they count as live), None when
        no lock exists or it is stale. Read-only: never removes, moves or writes anything."""
        path = data_dir.root / cls.NAME
        if not path.exists():
            return None
        holder = cls._read(path)
        if holder is None:
            if not path.exists():           # released between the two looks
                return None
            return f"ein Archivlauf (Laufsperre {path} nicht lesbar)"
        if cls._stale(holder):
            return None
        return cls._holder_text(holder)

    @staticmethod
    def _holder_text(holder: dict) -> str:
        where = "" if holder.get("host") == socket.gethostname() else f" auf {holder.get('host')}"
        return f"'{holder.get('command')}' (Prozess {holder.get('pid')}{where}, seit {holder.get('since')})"

    # --- acquire / release ---------------------------------------------------------------------------
    def _acquire(self) -> None:
        for _ in range(3):
            if self._create():
                return
            holder = self._read(self.path)
            if not self._stale(holder):
                raise ArchiveRunBusyError(self._busy_text(holder))
            self._remove_stale(holder)
        raise ArchiveRunBusyError(f"Gunnar, die Laufsperre {self.path} wechselt ständig den Besitzer - "
                                  "läuft gerade ein anderer Archivlauf? Nichts getan")

    def _create(self) -> bool:
        content = {"pid": os.getpid(), "host": socket.gethostname(), "command": self.command,
                   "since": dt.datetime.now().isoformat(timespec="seconds")}
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        except OSError as e:
            raise IntakeError(f"Laufsperre {self.path} nicht angelegt ({e.strerror or e}) - nichts getan") from None
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False)
        log.info("run lock taken: %s (%s)", self.path, self.command)
        return True

    def _release(self) -> None:
        holder = self._read(self.path)
        if holder is None or holder.get("pid") != os.getpid() or holder.get("host") != socket.gethostname():
            log.error("run lock %s is not ours any more (%s) - left as it is", self.path, holder)
            return
        try:
            self.path.unlink()
        except OSError as e:
            log.error("run lock %s not removed: %s", self.path, e)
            return
        log.info("run lock released: %s", self.path)

    # --- stale locks ---------------------------------------------------------------------------------
    @staticmethod
    def _read(path: Path) -> dict | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _stale(holder: dict | None) -> bool:
        if holder is None or holder.get("host") != socket.gethostname():
            return False
        pid = holder.get("pid")
        return isinstance(pid, int) and not ProcessProbe.alive(pid)

    def _remove_stale(self, holder: dict) -> None:
        aside = self.path.with_name(f"{self.NAME}.{os.getpid()}.alt")
        try:
            os.rename(self.path, aside)
        except FileNotFoundError:
            return                          # another run removed it first - try again
        except OSError as e:
            raise IntakeError(f"verwaiste Laufsperre {self.path} nicht entfernt ({e.strerror or e}) - "
                              "nichts getan") from None
        if self._read(aside) != holder:     # taken over in between: give it back
            try:
                os.rename(aside, self.path)
            except OSError:
                raise ArchiveRunBusyError(f"Gunnar, die Laufsperre {self.path} wurde während der Prüfung neu "
                                          f"vergeben; die übernommene liegt in {aside} - nichts getan") from None
            return
        aside.unlink()
        log.warning("stale run lock removed: pid %s (%s) since %s is not running any more",
                    holder.get("pid"), holder.get("command"), holder.get("since"))

    def _busy_text(self, holder: dict | None) -> str:
        if holder is None:
            return (f"Gunnar, ein anderer Archivlauf hält die Laufsperre {self.path} (Inhalt nicht lesbar) - "
                    "nichts getan. Läuft sicher keiner mehr, die Datei löschen und neu starten")
        return (f"Gunnar, es läuft schon ein Archivlauf: {self._holder_text(holder)} - nichts getan. "
                f"Bitte warten, bis er fertig ist; läuft er sicher nicht mehr, {self.path} löschen")
