"""The staging folder of one 'dokumente mails' run: <data dir>/inbox/mail/_archivlauf/<run>/, where
<run> is lauf-<host>-<pid>-<time>-<random> - every run (also a --dry-run, also a second one in the
same process) has its own, so no run ever empties or removes the folder of another.

Used as a context manager: entering creates the run's folder; folders of earlier runs of this
machine whose process is no longer running (ProcessProbe) are left-overs of a crash and removed;
anything else below _archivlauf/ (a living run's folder, another machine's, a name not of this
form) is not touched. Leaving removes the run's folder in every case (success, failure, budget
stop, abort, any exception), then _archivlauf/ when empty, and inbox/mail/ when empty and created
by this run.
Nothing else below inbox/mail/ is touched (the extracts of 'papierkram mail extract' stay).

The staged files lie below daten/inbox/, so the intake may delete a stored attachment and its JSON
(SourceRelease); whatever is left (failed, waiting, dry-run) goes with the folder - the mail still
has it, the next run extracts it again.

A folder that cannot be removed while another error is on its way is logged, not raised, so the
first error is the one Gunnar sees."""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import secrets
import shutil
import socket
from pathlib import Path

from ...core.data_dir import DataDir
from ..intake.process_probe import ProcessProbe
from .mail_source_error import MailSourceError

log = logging.getLogger("papierkram.documents.mailsource")


class MailStaging:
    MAIL_DIR = "mail"
    NAME = "_archivlauf"
    _RUN = re.compile(r"lauf-(?P<host>[A-Za-z0-9_]+)-(?P<pid>\d+)-\d{14}-[0-9a-f]{8}")

    def __init__(self, data_dir: DataDir):
        self.mail_inbox = data_dir.inbox / self.MAIL_DIR
        self.runs = self.mail_inbox / self.NAME
        self.path = self.runs / self._run_name()
        self._created_mail_inbox = False

    @classmethod
    def _host(cls) -> str:
        return re.sub(r"[^A-Za-z0-9_]", "_", socket.gethostname()) or "host"

    @classmethod
    def _run_name(cls) -> str:
        return (f"lauf-{cls._host()}-{os.getpid()}-{dt.datetime.now():%Y%m%d%H%M%S}-"
                f"{secrets.token_hex(4)}")

    def folder_of(self, mail_id: int) -> Path:
        return self.path / str(mail_id)

    def __enter__(self) -> "MailStaging":
        self._created_mail_inbox = not self.mail_inbox.exists()
        self._check_folder(self.runs)
        self._remove_crashed_runs()
        for attempt in range(3):            # another run may remove the empty _archivlauf/ meanwhile
            try:
                self.path.mkdir(parents=True)
                return self
            except FileNotFoundError:
                if attempt == 2:
                    raise MailSourceError(f"Zwischenordner {self.path} nicht angelegt - "
                                          "später erneut starten") from None
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self._remove(self.path)
        except (MailSourceError, OSError) as e:
            if exc is None:
                raise
            log.error("staging folder not removed (%s) while handling %s", e, exc_type.__name__)
            return
        # _archivlauf/ is the command's own: gone when empty; inbox/mail/ only when this run created it
        for folder, created in ((self.runs, True), (self.mail_inbox, self._created_mail_inbox)):
            try:
                if created and folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:                    # another run just put its folder there: it stays
                return

    def discard(self, mail_id: int) -> None:
        """drop what one mail left in staging (a mail that could not be read)"""
        self._remove(self.folder_of(mail_id))

    def _remove_crashed_runs(self) -> None:
        if not self.runs.is_dir():
            return
        for folder in sorted(self.runs.iterdir()):
            match = self._RUN.fullmatch(folder.name)
            if match is None or match["host"] != self._host() or ProcessProbe.alive(int(match["pid"])):
                continue
            try:
                self._remove(folder)
            except MailSourceError as e:      # a left-over that cannot go now does not block this run
                log.warning("left-over staging folder kept: %s", e)
                continue
            log.warning("left-over staging folder of a crashed run removed: %s", folder.name)

    @staticmethod
    def _check_folder(folder: Path) -> None:
        if folder.is_symlink() or folder.is_junction() or (folder.exists() and not folder.is_dir()):
            raise MailSourceError(f"{folder}: ist kein gewöhnlicher Ordner - nicht angefasst, bitte prüfen")

    def _remove(self, folder: Path) -> None:
        self._check_folder(folder)
        if not folder.exists():
            return
        try:
            shutil.rmtree(folder)
        except OSError as e:
            raise MailSourceError(f"Zwischenordner {folder} nicht gelöscht ({e.strerror or e}) - "
                                  "eine Datei darin ist noch offen? Später erneut starten") from None
        log.info("removed staging folder %s", folder)
