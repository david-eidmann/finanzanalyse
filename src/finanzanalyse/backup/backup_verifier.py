"""backup verify: the newest local snapshot is checked, the newest cloud snapshot is decrypted
into a temp folder inside the data dir and checked, the cloud settings parse, and every file of
each mirrored tree (bank, dokumente) has its encrypted copy and manifest entry (with full=True
every copy is decrypted and its SHA-256 compared).
A cloud snapshot older than the newest local one is a problem too: the cloud target has been
failing. Each part is checked on its own, one unreadable file does not hide the others."""
from __future__ import annotations

import logging
import tempfile
import tomllib
from pathlib import Path

from ..core.errors import BackupError, FinanzError
from ..core.file_hash import FileHash
from ..db.database_check import DatabaseCheck
from .age_cipher import AgeCipher
from .backup_layout import BackupLayout
from .backup_report import BackupReport
from .backup_service import BackupService
from .mirrored_tree import MirroredTree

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
        self.service.cloud_root()
        mismatch = self.service.identity.problem()
        for note in self.service.identity.notes:
            report.note(note)
        self.service.identity.notes.clear()
        if mismatch:
            report.problem(f"Cloud: {mismatch}")
        cipher = self.service.key_store.cipher()
        self.service.check_recipient(cipher)
        with tempfile.TemporaryDirectory(prefix="temp_verify_", dir=self.service.data_dir.root) as tmp:
            for part in (self._verify_cloud_db, self._verify_cloud_settings, self._verify_cloud_state):
                try:
                    part(report, cipher, Path(tmp))
                except BackupError as e:
                    report.problem(f"Cloud: {e}")
            for tree in self.service.trees:
                try:
                    self._verify_tree(report, cipher, Path(tmp), full, tree)
                except BackupError as e:
                    report.problem(f"Cloud ({tree.name}): {e}")

    def _verify_cloud_db(self, report: BackupReport, cipher: AgeCipher, tmp: Path) -> None:
        cloud = BackupLayout.daily_files(self.layout.cloud_db_dir, BackupLayout.DB_DAILY)
        if not cloud:
            report.problem(f"Cloud: keine DB-Sicherung in {self.layout.cloud_db_dir}")
            return
        day, newest = cloud[0]
        local = BackupLayout.daily_files(self.layout.local_dir, BackupLayout.DB_DAILY)
        if local and local[0][0] > day:
            report.problem(f"Cloud: der neueste Stand ist vom {day:%d.%m.%Y}, lokal gibt es schon den vom "
                           f"{local[0][0]:%d.%m.%Y} - die Cloud-Sicherung ist zuletzt fehlgeschlagen")
        plain = cipher.decrypt_file(newest, tmp / "check.db")
        problems = DatabaseCheck.file_problems(plain)
        for p in problems:
            report.problem(f"Cloud {newest.name}: {p}")
        if not problems:
            report.note(f"Cloud: {newest.name} lässt sich entschlüsseln und ist in Ordnung.")

    def _verify_cloud_settings(self, report: BackupReport, cipher: AgeCipher, tmp: Path) -> None:
        self._verify_cloud_toml(report, cipher, BackupLayout.SETTINGS_DAILY)

    def _verify_cloud_state(self, report: BackupReport, cipher: AgeCipher, tmp: Path) -> None:
        """older backups have no state copy: none found is fine"""
        self._verify_cloud_toml(report, cipher, BackupLayout.STATE_DAILY)

    def _verify_cloud_toml(self, report: BackupReport, cipher: AgeCipher, pattern) -> None:
        found = BackupLayout.daily_files(self.layout.cloud_db_dir, pattern)
        if not found:
            return
        newest = found[0][1]
        try:
            tomllib.loads(cipher.decrypt_bytes(newest.read_bytes(), newest.name).decode("utf-8"))
            report.note(f"Cloud: {newest.name} lässt sich entschlüsseln.")
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            report.problem(f"Cloud {newest.name}: kein gültiges TOML ({e})")

    def _verify_tree(self, report: BackupReport, cipher: AgeCipher, tmp: Path, full: bool,
                     tree: MirroredTree) -> None:
        current = tree.files()
        manifest = self.service.load_manifest(cipher, tree)
        missing = []
        for rel, (sha, _size) in current.items():
            entry = manifest.entries.get(rel)
            if entry is None or entry.sha256 != sha or not self.layout.cloud_tree_blob(tree, sha).is_file():
                missing.append(rel)
        for rel in missing:
            report.problem(f"Cloud: {tree.label} {rel} ist noch nicht (in diesem Stand) gesichert")
        checked = 0
        if full:
            for rel, entry in manifest.entries.items():
                blob = self.layout.cloud_tree_blob(tree, entry.sha256)
                if not blob.is_file():
                    report.problem(f"Cloud: verschlüsselte Kopie von {tree.name}/{rel} fehlt")
                    continue
                try:
                    plain = cipher.decrypt_file(blob, tmp / "tree.bin")
                except BackupError as e:
                    report.problem(f"Cloud: Kopie von {tree.name}/{rel}: {e}")
                    continue
                if FileHash.sha256(plain) != entry.sha256:
                    report.problem(f"Cloud: Kopie von {tree.name}/{rel} passt nicht zu ihrem SHA-256")
                plain.unlink()
                checked += 1
        report.note(f"Cloud: {len(current) - len(missing)} von {len(current)} {tree.label_plural} gesichert"
                    + (f", {checked} entschlüsselt und geprüft." if full else "."))
