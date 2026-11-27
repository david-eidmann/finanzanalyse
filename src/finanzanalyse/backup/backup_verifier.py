"""backup verify: the newest local snapshot is checked, the newest cloud snapshot is decrypted
into a temp folder inside the data dir and checked, the cloud settings parse, and every raw bank
file has its encrypted copy (with full=True every copy is decrypted and its SHA-256 compared)."""
from __future__ import annotations

import logging
import tempfile
import tomllib
from pathlib import Path

from ..core.errors import FinanzError
from ..core.file_hash import FileHash
from ..db.database_check import DatabaseCheck
from .backup_layout import BackupLayout
from .backup_report import BackupReport
from .backup_service import BackupService

log = logging.getLogger("finanzanalyse.backup.verify")


class BackupVerifier:
    def __init__(self, service: BackupService):
        self.service = service
        self.layout = service.layout

    def verify(self, full: bool = False) -> BackupReport:
        report = BackupReport()
        self._verify_local(report)
        if self.layout.cloud_dir is None:
            report.note("Keine Cloud-Sicherung eingerichtet ([backup] cloud_dir ist leer).")
        else:
            try:
                self._verify_cloud(report, full)
            except FinanzError as e:
                report.problem(f"Cloud: {e}")
        for p in report.problems:
            log.warning("verify: %s", p)
        return report

    def _verify_local(self, report: BackupReport) -> None:
        newest = self.layout.newest_local_db()
        if newest is None:
            report.problem(f"Lokal: keine Sicherung in {self.layout.local_dir}")
            return
        problems = DatabaseCheck.file_problems(newest)
        for p in problems:
            report.problem(f"Lokal {newest.name}: {p}")
        if not problems:
            report.note(f"Lokal: {newest.name} ist in Ordnung.")

    def _verify_cloud(self, report: BackupReport, full: bool) -> None:
        cipher = self.service.key_store.cipher()
        self.service.check_recipient(cipher)
        newest = self.layout.newest_cloud_db()
        if newest is None:
            report.problem(f"Cloud: keine DB-Sicherung in {self.layout.cloud_db_dir}")
        with tempfile.TemporaryDirectory(prefix="temp_verify_", dir=self.service.data_dir.root) as tmp:
            if newest is not None:
                plain = cipher.decrypt_file(newest, Path(tmp) / "check.db")
                problems = DatabaseCheck.file_problems(plain)
                for p in problems:
                    report.problem(f"Cloud {newest.name}: {p}")
                if not problems:
                    report.note(f"Cloud: {newest.name} lässt sich entschlüsseln und ist in Ordnung.")
            settings = BackupLayout.daily_files(self.layout.cloud_db_dir, BackupLayout.SETTINGS_DAILY)
            if settings:
                name = settings[0][1].name
                try:
                    tomllib.loads(cipher.decrypt_bytes(settings[0][1].read_bytes(), name).decode("utf-8"))
                    report.note(f"Cloud: {name} lässt sich entschlüsseln.")
                except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
                    report.problem(f"Cloud {name}: kein gültiges TOML ({e})")
            self._verify_bank(report, cipher, Path(tmp), full)

    def _verify_bank(self, report: BackupReport, cipher, tmp: Path, full: bool) -> None:
        current = self.service.bank_files()
        manifest = self.service.load_manifest(cipher)
        missing = []
        for rel, (sha, _size) in current.items():
            entry = manifest.entries.get(rel)
            if entry is None or entry.sha256 != sha or not self.layout.cloud_bank_blob(sha).is_file():
                missing.append(rel)
        for rel in missing:
            report.problem(f"Cloud: Bankdatei {rel} ist noch nicht (in diesem Stand) gesichert")
        checked = 0
        if full:
            for rel, entry in manifest.entries.items():
                blob = self.layout.cloud_bank_blob(entry.sha256)
                if not blob.is_file():
                    report.problem(f"Cloud: verschlüsselte Kopie von {rel} fehlt")
                    continue
                plain = cipher.decrypt_file(blob, tmp / "bank.bin")
                if FileHash.sha256(plain) != entry.sha256:
                    report.problem(f"Cloud: Kopie von {rel} passt nicht zu ihrem SHA-256")
                plain.unlink()
                checked += 1
        report.note(f"Cloud: {len(current) - len(missing)} von {len(current)} Bankdateien gesichert"
                    + (f", {checked} entschlüsselt und geprüft." if full else "."))
