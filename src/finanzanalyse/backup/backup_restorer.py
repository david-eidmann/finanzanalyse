"""backup restore: puts a snapshot back as daten/finanz.db, optionally settings.toml and the raw
bank files from the cloud. The chosen snapshot is staged as temp_restore_finanz.db and checked
first; an existing database is saved as finanz-before-restore-*.db, its WAL folded in and
removed, and only then replaced. Works on a fresh machine (empty data dir) - see docs/backup.md."""
from __future__ import annotations

import contextlib
import datetime
import logging
import os
import sqlite3
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.errors import BackupError
from ..core.file_hash import FileHash
from ..db.database_check import DatabaseCheck
from .backup_layout import BackupLayout
from .backup_report import BackupReport
from .backup_service import BackupService

log = logging.getLogger("finanzanalyse.backup.restore")


class BackupRestorer:
    SOURCES = ("local", "cloud")

    def __init__(self, service: BackupService):
        self.service = service
        self.layout = service.layout
        self.data_dir = service.data_dir

    def restore(self, source: str = "local", day: datetime.date | None = None,
                file: Path | None = None, with_settings: bool = False,
                with_bank: bool = False) -> BackupReport:
        if source not in self.SOURCES:
            raise BackupError(f"Quelle {source!r}: erlaubt sind {', '.join(self.SOURCES)}")
        report = BackupReport()
        self.data_dir.create()
        snapshot = Path(file) if file else self._pick(source, day)
        self._restore_db(snapshot, report)
        if with_settings:
            self._restore_settings(snapshot, report)
        if with_bank:
            self._restore_bank(report)
        return report

    # --- choosing ----------------------------------------------------------------------
    def _pick(self, source: str, day: datetime.date | None) -> Path:
        folder = self.layout.local_dir if source == "local" else self._cloud_db_dir()
        files = BackupLayout.daily_files(folder, BackupLayout.DB_DAILY)
        if source == "cloud":
            files = [(d, p) for d, p in files if p.name.endswith(BackupLayout.AGE)]
        if day is not None:
            files = [(d, p) for d, p in files if d == day]
        if not files:
            what = f"vom {day:%d.%m.%Y}" if day else "überhaupt"
            raise BackupError(f"Keine Sicherung {what} in {folder}")
        return files[0][1]

    def _cloud_db_dir(self) -> Path:
        if self.layout.cloud_dir is None:
            raise BackupError("Kein Cloud-Ordner bekannt - [backup] cloud_dir setzen oder --cloud-dir angeben")
        return self.layout.cloud_db_dir

    def _plain_copy(self, source: Path, target: Path) -> Path:
        """decrypt (.age) or copy source to target, atomically"""
        if source.name.endswith(BackupLayout.AGE):
            cipher = self.service.key_store.cipher()
            if self.layout.cloud_dir is not None and self.layout.cloud_recipient.is_file():
                self.service.check_recipient(cipher)
            return cipher.decrypt_file(source, target)
        return AtomicWriter(target).write_bytes(source.read_bytes())

    # --- database ----------------------------------------------------------------------
    def _restore_db(self, snapshot: Path, report: BackupReport) -> None:
        if not snapshot.is_file():
            raise BackupError(f"Sicherung {snapshot} fehlt")
        db_path = self.data_dir.db_path
        staged = db_path.with_name("temp_restore_" + db_path.name)
        try:
            self._plain_copy(snapshot, staged)
            problems = DatabaseCheck.file_problems(staged)
            if problems:
                raise BackupError(f"{snapshot.name} ist beschädigt, nichts wiederhergestellt: {problems[0]}")
            if db_path.exists():
                saved = self.service.safety_snapshot("restore")
                report.note(f"Bisherige Datenbank gesichert als {saved.name}.")
                self._release_wal(db_path)
            os.replace(staged, db_path)
        finally:
            with contextlib.suppress(FileNotFoundError):
                staged.unlink()
        log.info("restored %s from %s", db_path, snapshot)
        report.note(f"Datenbank aus {snapshot.name} wiederhergestellt.")

    @staticmethod
    def _release_wal(db_path: Path) -> None:
        """fold the WAL into the old file and drop -wal/-shm, so they cannot be replayed
        onto the restored file"""
        con = sqlite3.connect(str(db_path))
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.execute("PRAGMA journal_mode = DELETE")
        finally:
            con.close()
        for suffix in ("-wal", "-shm"):
            with contextlib.suppress(FileNotFoundError):
                Path(str(db_path) + suffix).unlink()

    # --- settings and bank files -------------------------------------------------------
    def _restore_settings(self, snapshot: Path, report: BackupReport) -> None:
        m = BackupLayout.DB_DAILY.match(snapshot.name)
        if not m:
            raise BackupError(f"{snapshot.name}: zu dieser Datei gibt es keine Einstellungs-Sicherung")
        day = datetime.date.fromisoformat(m.group(1))
        name = BackupLayout.settings_name(day) + (BackupLayout.AGE if snapshot.name.endswith(BackupLayout.AGE) else "")
        source = snapshot.with_name(name)
        if not source.is_file():
            report.problem(f"Einstellungen {name} fehlen in der Sicherung")
            return
        self._plain_copy(source, self.data_dir.settings_path)
        report.note(f"Einstellungen aus {name} wiederhergestellt.")

    def _restore_bank(self, report: BackupReport) -> None:
        self._cloud_db_dir()
        cipher = self.service.key_store.cipher()
        self.service.check_recipient(cipher)
        manifest = self.service.load_manifest(cipher)
        restored = present = 0
        for rel, entry in manifest.entries.items():
            target = self.data_dir.bank / rel
            if target.exists():
                if FileHash.sha256(target) != entry.sha256:
                    report.problem(f"Bankdatei {rel} existiert mit anderem Inhalt - nicht überschrieben")
                present += 1
                continue
            blob = self.layout.cloud_bank_blob(entry.sha256)
            if not blob.is_file():
                report.problem(f"Verschlüsselte Kopie von {rel} fehlt im Cloud-Ordner")
                continue
            cipher.decrypt_file(blob, target)
            if FileHash.sha256(target) != entry.sha256:
                target.unlink()
                report.problem(f"Kopie von {rel} passt nicht zu ihrem SHA-256 - entfernt")
                continue
            restored += 1
        report.note(f"Bankdateien: {restored} wiederhergestellt, {present} waren schon da.")
