"""backup restore: puts a snapshot back as daten/finanz.db, optionally settings.toml and the files
of mirrored trees (raw bank files, document archive) from the cloud. A tree file that exists
already is never overwritten. The chosen snapshot is staged as temp_restore_finanz.db and checked
first; an existing database is saved as finanz-before-restore-*.db (a damaged one that can no
longer be read is kept byte for byte as finanz-before-damaged-*.db), its WAL folded in and
removed, and only then replaced. Works on a fresh machine (empty data dir) - see docs/backup.md."""
from __future__ import annotations

import contextlib
import datetime
import logging
import os
import sqlite3
from pathlib import Path
from typing import Iterable

from ..core.atomic_writer import AtomicWriter
from ..core.errors import BackupError
from ..core.file_hash import FileHash
from ..db.database_check import DatabaseCheck
from .backup_layout import BackupLayout
from .backup_report import BackupReport
from .backup_service import BackupService
from .mirrored_tree import MirroredTree
from .removed_documents import RemovedDocuments

log = logging.getLogger("papierkram.backup.restore")


class BackupRestorer:
    SOURCES = ("local", "cloud")

    def __init__(self, service: BackupService):
        self.service = service
        self.layout = service.layout
        self.data_dir = service.data_dir

    def restore(self, source: str = "local", day: datetime.date | None = None,
                file: Path | None = None, with_settings: bool = False,
                trees: Iterable[str] = ()) -> BackupReport:
        """trees: names of the mirrored trees ('bank', 'dokumente') whose missing files come back
        from the cloud"""
        if source not in self.SOURCES:
            raise BackupError(f"Quelle {source!r}: erlaubt sind {', '.join(self.SOURCES)}")
        report = BackupReport()
        # everything that can be refused is checked before the first file is touched
        chosen = [self.service.tree(name) for name in dict.fromkeys(trees)]
        snapshot = Path(file) if file else self._pick(source, day)
        if not snapshot.is_file():
            raise BackupError(f"Sicherung {snapshot} fehlt")
        settings = self._sibling_source(snapshot, BackupLayout.settings_name) if with_settings else None
        if chosen:
            self.service.cloud_root()
        self.data_dir.create()
        self._restore_db(snapshot, report)
        if settings is not None:
            self._restore_settings(settings, report)
            self._restore_state(self._sibling_source(snapshot, BackupLayout.state_name), report)
        for tree in chosen:
            try:
                self._restore_tree(report, tree)
            except BackupError as e:  # the database is back already - report, do not hide that
                report.problem(f"{tree.label_plural} nicht wiederhergestellt: {e}")
        return report

    # --- choosing ----------------------------------------------------------------------
    def _pick(self, source: str, day: datetime.date | None) -> Path:
        folder = self.layout.local_dir
        if source == "cloud":
            self.service.cloud_root()
            folder = self.layout.cloud_db_dir
        files = BackupLayout.daily_files(folder, BackupLayout.DB_DAILY)
        if source == "cloud":
            files = [(d, p) for d, p in files if p.name.endswith(BackupLayout.AGE)]
        if day is not None:
            files = [(d, p) for d, p in files if d == day]
        if not files:
            what = f"vom {day:%d.%m.%Y}" if day else "überhaupt"
            raise BackupError(f"Keine Sicherung {what} in {folder}")
        return files[0][1]

    def _plain_copy(self, source: Path, target: Path) -> Path:
        """decrypt (.age) or copy source to target, atomically"""
        if source.name.endswith(BackupLayout.AGE):
            cipher = self.service.key_store.cipher()
            if self.layout.cloud_dir is not None and self.layout.cloud_recipient.is_file():
                self.service.check_recipient(cipher)
            return cipher.decrypt_file(source, target)
        return AtomicWriter(target).copy_from(source)

    # --- database ----------------------------------------------------------------------
    def _restore_db(self, snapshot: Path, report: BackupReport) -> None:
        db_path = self.data_dir.db_path
        staged = db_path.with_name("temp_restore_" + db_path.name)
        try:
            self._plain_copy(snapshot, staged)
            problems = DatabaseCheck.file_problems(staged)
            if problems:
                raise BackupError(f"{snapshot.name} ist beschädigt, nichts wiederhergestellt: {problems[0]}")
            if db_path.exists():
                self._set_aside(db_path, report)
            os.replace(staged, db_path)
        finally:
            with contextlib.suppress(FileNotFoundError):
                staged.unlink()
        log.info("restored %s from %s", db_path, snapshot)
        report.note(f"Datenbank aus {snapshot.name} wiederhergestellt.")

    def _set_aside(self, db_path: Path, report: BackupReport) -> None:
        """save the database that is about to be replaced and release its -wal/-shm. A damaged
        database - the main reason for a restore - must not block it: it is kept as it is."""
        try:
            saved = self.service.safety_snapshot("restore")
            report.note(f"Bisherige Datenbank gesichert als {saved.name}.")
            readable = True
        except BackupError as e:
            saved = self.service.keep_damaged()
            report.note(f"Bisherige Datenbank war nicht mehr lesbar ({e}); "
                        f"unverändert aufgehoben als {saved.name}.")
            readable = False
        self._release_wal(db_path, readable)

    @staticmethod
    def _release_wal(db_path: Path, readable: bool) -> None:
        """fold the WAL into the old file and drop -wal/-shm, so they cannot be replayed onto
        the restored file; refuses when another program still has the database open"""
        if readable:
            in_use = BackupError(f"{db_path.name} ist noch in einem anderen Programm geöffnet - bitte "
                                 "schließen und die Wiederherstellung wiederholen (nichts wurde ersetzt)")
            try:
                con = sqlite3.connect(str(db_path), timeout=1)
                try:
                    busy = con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
                    mode = con.execute("PRAGMA journal_mode = DELETE").fetchone()[0]
                finally:
                    con.close()
            except sqlite3.OperationalError as e:  # 'database is locked': somebody else holds it
                raise in_use from e
            if busy or str(mode).lower() == "wal":
                raise in_use
        for suffix in ("-wal", "-shm"):
            with contextlib.suppress(FileNotFoundError):
                Path(str(db_path) + suffix).unlink()

    # --- settings and mirrored trees -------------------------------------------------------
    @staticmethod
    def _sibling_source(snapshot: Path, name_for_day) -> Path:
        """the settings or state file saved together with a daily snapshot"""
        m = BackupLayout.DB_DAILY.match(snapshot.name)
        if not m:
            raise BackupError(f"{snapshot.name}: zu dieser Datei gibt es keine Einstellungs-Sicherung "
                              "(--settings geht nur mit einem Tagesstand)")
        day = datetime.date.fromisoformat(m.group(1))
        age = BackupLayout.AGE if snapshot.name.endswith(BackupLayout.AGE) else ""
        return snapshot.with_name(name_for_day(day) + age)

    def _restore_settings(self, source: Path, report: BackupReport) -> None:
        if not source.is_file():
            report.problem(f"Einstellungen {source.name} fehlen in der Sicherung")
            return
        self._plain_copy(source, self.data_dir.settings_path)
        report.note(f"Einstellungen aus {source.name} wiederhergestellt.")

    def _restore_state(self, source: Path, report: BackupReport) -> None:
        """state.toml belongs to the settings; backups from before it existed have none (no error)"""
        if not source.is_file():
            report.note(f"{source.name} gibt es in dieser Sicherung nicht (ältere Sicherung) - "
                        "state.toml unverändert.")
            return
        self._plain_copy(source, self.data_dir.state_path)
        report.note(f"Zustand aus {source.name} wiederhergestellt.")

    def _restore_tree(self, report: BackupReport, tree: MirroredTree) -> None:
        """every manifest entry whose file is missing locally comes back, checked against its
        SHA-256; an existing file is left alone (for a mutable tree a different content is the
        normal case of a later edit, for an immutable one a problem). A missing file whose content
        lies locally under another path was moved by hand and is not brought back a second time."""
        self.service.cloud_root()
        cipher = self.service.key_store.cipher()
        self.service.check_recipient(cipher)
        manifest = self.service.load_manifest(cipher, tree)
        restored = present = 0
        local: set[str] | None = None     # sha256 of every local file, read when first needed
        removed: RemovedDocuments | None = None
        skipped: set[str] = set()
        # the removal record first: what it names must not come back (an older manifest may still list it)
        entries = sorted(manifest.entries.items(), key=lambda item: item[0] != RemovedDocuments.RECORD_NAME)
        for rel, entry in entries:
            if tree.name == RemovedDocuments.TREE and rel != RemovedDocuments.RECORD_NAME:
                if removed is None:
                    removed = self._removed(report)
                if removed.blocks(rel, entry):
                    skipped.add(removed.paths.get(rel) or removed.shas[entry.sha256])
                    continue
            try:
                target = tree.local_path(rel)
            except BackupError as e:
                report.problem(str(e))
                continue
            if target.exists():
                if not target.is_file() or FileHash.sha256(target) != entry.sha256:
                    if tree.immutable or not target.is_file():
                        report.problem(f"{tree.label} {rel} existiert mit anderem Inhalt - nicht überschrieben")
                    else:
                        report.note(f"{tree.label} {rel} ist lokal anders als in der Sicherung "
                                    "(später geändert?) - nicht überschrieben")
                present += 1
                continue
            if local is None:
                local = {sha for sha, _size in tree.files().values()}
            if entry.sha256 in local:
                report.note(f"{tree.label} {rel} fehlt, derselbe Inhalt liegt aber unter einem anderen Pfad "
                            "(verschoben?) - nicht zurückgeholt")
                present += 1
                continue
            blob = self.layout.cloud_tree_blob(tree, entry.sha256)
            if not blob.is_file():
                report.problem(f"Verschlüsselte Kopie von {tree.name}/{rel} fehlt im Cloud-Ordner")
                continue
            try:
                cipher.decrypt_file(blob, target)
            except BackupError as e:  # one bad copy must not keep the others from coming back
                report.problem(f"{tree.label} {rel}: {e}")
                continue
            if FileHash.sha256(target) != entry.sha256:
                target.unlink()
                report.problem(f"Kopie von {tree.name}/{rel} passt nicht zu ihrem SHA-256 - entfernt")
                continue
            restored += 1
        report.note(f"{tree.label_plural} ({tree.name}): {restored} wiederhergestellt, {present} waren schon da.")
        if skipped:
            report.note(f"{len(skipped)} von Gunnar entfernte(s) Dokument(e) nicht zurückgeholt (Vermerk "
                        f"{RemovedDocuments.RECORD_NAME}; wieder zulassen: 'papierkram dokumente entfernen "
                        "--wiederzulassen <id>').")
        if restored and tree.restore_hint:
            report.note(tree.restore_hint)

    def _removed(self, report: BackupReport) -> RemovedDocuments:
        """the removal record as it lies now (restored first); unreadable: a problem, and nothing is held
        back - a document that has to be removed again is better than one that is lost"""
        try:
            return RemovedDocuments.load(self.data_dir)
        except BackupError as e:
            report.problem(str(e))
            return RemovedDocuments()
