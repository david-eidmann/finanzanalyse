"""Backup run: a daily snapshot of finanz.db plus settings.toml into <data dir>/backups (plain)
and, if [backup] cloud_dir is set, the same files age-encrypted into the cloud folder together
with every file of the mirrored trees daten/bank and daten/dokumente (MirroredTree: each content
once, opaque name, encrypted manifest per tree).
Each target is handled on its own, so a missing cloud drive does not stop the local copy;
the result lists the failures - whoever calls run() or run_if_due() has to show them to Gunnar
(commands use AppContext.backup_if_due, which does). See docs/backup.md."""
from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Callable

from ..core.atomic_writer import AtomicWriter
from ..core.config import Config
from ..core.data_dir import DataDir
from ..core.errors import BackupError, BackupKeyError, FinanzError
from ..core.file_hash import FileHash
from ..core.machine_state import MachineState
from .age_cipher import AgeCipher
from .backup_layout import BackupLayout
from .backup_result import BackupResult
from .backup_rotation import BackupRotation
from .cloud_identity import CloudIdentity
from .database_snapshot import DatabaseSnapshot
from .key_store import KeyStore
from .mirrored_tree import MirroredTree
from .removed_documents import RemovedDocuments
from .target_result import TargetResult
from .tree_manifest import TreeManifest

log = logging.getLogger("finanzanalyse.backup")


class BackupService:
    SAFETY_COPIES_KEPT = 5
    UPLOAD_ATTEMPTS = 3

    def __init__(self, data_dir: DataDir, config: Config, key_store: KeyStore | None = None):
        self.data_dir = data_dir
        self.config = config
        self._key_store = key_store
        cloud = Path(config.backup_cloud_dir) if config.backup_cloud_dir else None
        self.layout = BackupLayout(data_dir.backups, cloud)
        self.trees = MirroredTree.for_data_dir(data_dir)
        self.rotation = BackupRotation(config.backup_keep_days)
        self.identity = CloudIdentity(self.layout, config, MachineState(data_dir.state_path),
                                      data_dir.settings_path)

    @property
    def key_store(self) -> KeyStore:
        if self._key_store is None:
            self._key_store = KeyStore(self.config.backup_keyring_service)
        return self._key_store

    # --- the daily run -----------------------------------------------------------------
    def run(self, today: datetime.date | None = None, adopt_cloud: bool = False) -> BackupResult:
        """works on the database as it is (no migration first); adopt_cloud: take the cloud
        folder as the target although its identity does not match (see CloudIdentity)"""
        today = today or datetime.date.today()
        result = BackupResult(datetime.datetime.now())
        local = self._target("lokal", self.layout.local_dir, lambda t: self._run_local(t, today))
        result.targets.append(local)
        if self.layout.cloud_dir is not None:
            if local.error:
                result.targets.append(TargetResult("Cloud", str(self.layout.cloud_dir),
                                                   error="übersprungen, die lokale Sicherung fehlte"))
            else:
                result.targets.append(self._target("Cloud", self.layout.cloud_dir,
                                                   lambda t: self._run_cloud(t, today, adopt_cloud)))
        return result

    def run_if_due(self, now: datetime.datetime | None = None) -> BackupResult | None:
        """run when the newest local snapshot is older than [backup] auto_after_hours; None when
        not due. Call it after the import is committed (a snapshot does not see an open
        transaction) and show result.complaints() - or use AppContext.backup_if_due()."""
        now = now or datetime.datetime.now()
        last = self.last_backup_time()
        due = datetime.timedelta(hours=self.config.backup_auto_after_hours)
        if last is not None and now - last < due:
            log.debug("backup not due, last one %s", last)
            return None
        return self.run(now.date())

    def last_backup_time(self) -> datetime.datetime | None:
        newest = self.layout.newest_local_db()
        return datetime.datetime.fromtimestamp(newest.stat().st_mtime) if newest else None

    def safety_snapshot(self, kind: str) -> Path:
        """a timestamped plain copy before a migration ('migration') or restore ('restore');
        the newest SAFETY_COPIES_KEPT of each kind stay. Raises BackupError for a damaged
        database (see keep_damaged)."""
        target = self.layout.local_dir / BackupLayout.stamped_name(kind, datetime.datetime.now())
        DatabaseSnapshot.create(self.data_dir.db_path, target)
        pattern = {"migration": BackupLayout.BEFORE_MIGRATION, "restore": BackupLayout.BEFORE_RESTORE}[kind]
        BackupRotation.prune_newest(self.layout.local_dir, pattern, self.SAFETY_COPIES_KEPT)
        log.info("safety snapshot %s", target)
        return target

    def keep_damaged(self) -> Path:
        """a byte copy of a database that can no longer be snapshotted (and of its -wal), put
        aside before a restore replaces it; never rotated away"""
        db_path = self.data_dir.db_path
        target = self.layout.local_dir / BackupLayout.stamped_name("damaged", datetime.datetime.now())
        AtomicWriter(target).copy_from(db_path)
        wal = Path(str(db_path) + "-wal")
        if wal.is_file():
            AtomicWriter(Path(str(target) + "-wal")).copy_from(wal)
        log.warning("damaged database kept as %s", target)
        return target

    # --- targets -----------------------------------------------------------------------
    @staticmethod
    def _target(name: str, folder: Path, work) -> TargetResult:
        t = TargetResult(name, str(folder))
        try:
            work(t)
            log.info("backup %s into %s ok: %d written, %d rotated away, uploaded %s",
                     name, folder, t.files_written, t.files_removed, t.uploaded)
        except (FinanzError, OSError) as e:  # missing drive, full disk, no key ... - recorded, not hidden
            log.warning("backup %s into %s failed: %s", name, folder, e)
            t.error = f"{e.__class__.__name__}: {e}" if isinstance(e, OSError) else str(e)
        return t

    def _run_local(self, t: TargetResult, today: datetime.date) -> None:
        folder = self.layout.local_dir
        folder.mkdir(parents=True, exist_ok=True)
        DatabaseSnapshot.create(self.data_dir.db_path, folder / BackupLayout.db_name(today))
        t.files_written += 1
        t.files_written += self._copy_config_files(today)
        t.files_removed += len(self.rotation.rotate(folder))

    def _config_files(self) -> list[tuple[Path, Callable[[datetime.date], str]]]:
        """(source, day -> backup file name) of the files saved next to the database"""
        return [(self.data_dir.settings_path, BackupLayout.settings_name),
                (self.data_dir.state_path, BackupLayout.state_name)]

    def _copy_config_files(self, today: datetime.date) -> int:
        """settings.toml and state.toml (when they exist) as the day's plain copies"""
        copied = 0
        for source, name in self._config_files():
            if source.is_file():
                AtomicWriter(self.layout.local_dir / name(today)).copy_from(source)
                copied += 1
        return copied

    def _run_cloud(self, t: TargetResult, today: datetime.date, adopt: bool) -> None:
        cipher = self.key_store.cipher()  # before touching the cloud folder
        self.identity.cloud_id  # settles the one-time takeover from settings.toml before the copy below
        note = self.identity.claim(self.cloud_root(must_exist=False), adopt)
        if note:
            t.warnings.append(note)
        t.warnings.extend(self.identity.notes)
        self.identity.notes.clear()
        if self.identity.changed:
            self._copy_config_files(today)  # the day's state copy carries the new cloud_id
        self.check_recipient(cipher, create=True)
        self.layout.cloud_db_dir.mkdir(exist_ok=True)
        for name in (BackupLayout.db_name(today), BackupLayout.settings_name(today),
                     BackupLayout.state_name(today)):
            source = self.layout.local_dir / name
            if source.is_file():
                cipher.encrypt_file(source, self.layout.cloud_db_dir / (name + BackupLayout.AGE))
                t.files_written += 1
        t.files_removed += len(self.rotation.rotate(self.layout.cloud_db_dir))
        self._mirror_trees(cipher, today, t)

    def cloud_root(self, must_exist: bool = True) -> Path:
        """the cloud folder, or BackupError when none is configured or it cannot be reached
        (drive not connected); must_exist=False only checks the drive - CloudIdentity.claim
        decides whether it may be made"""
        root = self.layout.cloud_dir
        if root is None:
            raise BackupError("Kein Cloud-Ordner bekannt - [backup] cloud_dir setzen oder --cloud-dir angeben")
        if not Path(root.anchor).exists():
            raise BackupError(f"Cloud-Ordner {root}: Laufwerk {root.anchor} fehlt (nicht verbunden?) - "
                              "es wird nichts angelegt")
        if must_exist and not root.is_dir():
            raise BackupError(f"Cloud-Ordner {root} gibt es nicht (noch nie gesichert oder nicht verbunden?)")
        return root

    def check_recipient(self, cipher: AgeCipher, create: bool = False) -> None:
        """the cloud folder belongs to one key; refuse to mix keys in it"""
        path = self.layout.cloud_recipient
        if path.is_file():
            stored = path.read_text(encoding="utf-8").strip()
            if stored != cipher.recipient:
                raise BackupKeyError(f"Der Cloud-Ordner {self.layout.cloud_dir} gehört zu einem anderen "
                                     f"Schlüssel ({stored[:12]}...) als dem aus der Anmeldeinformations"
                                     f"verwaltung ({cipher.recipient[:12]}...)")
        elif create:
            AtomicWriter(path).write_text(cipher.recipient + "\n")
        else:
            raise BackupError(f"{path} fehlt - ist {self.layout.cloud_dir} ein Sicherungsordner?")

    # --- mirrored trees (raw bank files, document archive) ------------------------------
    def tree(self, name: str) -> MirroredTree:
        for tree in self.trees:
            if tree.name == name:
                return tree
        raise BackupError(f"Unbekannter gesicherter Ordner {name!r} "
                          f"(bekannt: {', '.join(t.name for t in self.trees)})")

    def load_manifest(self, cipher: AgeCipher, tree: MirroredTree) -> TreeManifest:
        """the tree's manifest from the cloud; none there yet = empty"""
        path = self.layout.cloud_tree_manifest(tree)
        if not path.is_file():
            return TreeManifest()
        return TreeManifest.from_json(cipher.decrypt_bytes(path.read_bytes(), path.name), path.name)

    def _mirror_trees(self, cipher: AgeCipher, today: datetime.date, t: TargetResult) -> None:
        """every tree on its own: a broken manifest of one tree does not keep the other one from
        being backed up; the failures end up together as the target's error"""
        failures = []
        for tree in self.trees:
            try:
                t.uploaded[tree.name] = self._mirror(cipher, tree, today, t)
            except (FinanzError, OSError) as e:
                log.warning("mirroring %s failed: %s", tree.name, e)
                text = f"{e.__class__.__name__}: {e}" if isinstance(e, OSError) else str(e)
                failures.append(f"{tree.label_plural} ({tree.name}): {text}")
        if failures:
            raise BackupError("; ".join(failures))

    def _mirror(self, cipher: AgeCipher, tree: MirroredTree, today: datetime.date, t: TargetResult) -> int:
        """uploads every content not in the cloud yet, then the updated manifest (only after
        all its blobs exist); returns the number of uploaded files"""
        current = tree.files()
        manifest = self.load_manifest(cipher, tree)
        self.layout.cloud_tree_dir(tree).mkdir(exist_ok=True)
        uploaded = 0
        for rel, (sha, _size) in list(current.items()):
            if not self.layout.cloud_tree_blob(tree, sha).is_file():
                try:
                    current[rel] = self._upload(cipher, tree, rel, sha)
                except FileNotFoundError:   # removed since it was listed: as if it had not been there
                    log.info("%s file %s vanished during the run, not backed up", tree.name, rel)
                    del current[rel]
                    continue
                uploaded += 1
        for rel in manifest.update(current, today):
            before = manifest.entries[rel].replaced[-1]
            if not tree.immutable:
                log.info("%s file %s changed, uploaded again, earlier content %s stays", tree.name, rel, before)
                continue
            log.warning("%s file %s changed, earlier content %s stays in the cloud", tree.name, rel, before)
            t.warnings.append(f"{tree.label} {rel} hat einen anderen Inhalt als bei der letzten Sicherung "
                              f"({tree.label_plural} sollen unverändert bleiben); der frühere Stand bleibt "
                              f"als {tree.name}\\{before}.age erhalten")
        purged, blobs = self._purge_removed(tree, manifest, set(current), t)
        AtomicWriter(self.layout.cloud_tree_manifest(tree)).write_bytes(cipher.encrypt_bytes(manifest.to_json()))
        for sha in sorted(blobs):       # only after the manifest no longer names them
            self.layout.cloud_tree_blob(tree, sha).unlink(missing_ok=True)
        if purged:
            t.documents_purged += purged
            log.info("%d removed document(s) deleted from the backup (%d blob(s))", purged, len(blobs))
        return uploaded

    def _purge_removed(self, tree: MirroredTree, manifest: TreeManifest, present: set[str],
                       t: TargetResult) -> tuple[int, set[str]]:
        """the archive tree only: entries and blobs of documents on the removal record (RemovedDocuments);
        an unreadable record purges nothing and is a warning"""
        if tree.name != RemovedDocuments.TREE:
            return 0, set()
        try:
            removed = RemovedDocuments.load(self.data_dir)
        except BackupError as e:
            log.warning("%s", e)
            t.warnings.append(str(e))
            return 0, set()
        return removed.purge(manifest, present) if removed else (0, set())

    def _upload(self, cipher: AgeCipher, tree: MirroredTree, rel: str, sha: str) -> tuple[str, int]:
        """encrypts the file into <tree>/<sha>.age and hashes it again afterwards: a file that
        was rewritten while it was read (a sidecar saved during the run) must not end up under
        the hash of other content. Returns (sha256, size) of what was uploaded."""
        source = tree.root / rel
        for _attempt in range(self.UPLOAD_ATTEMPTS):
            blob = self.layout.cloud_tree_blob(tree, sha)
            existed = blob.is_file()
            if not existed:
                cipher.encrypt_file(source, blob)
            try:
                after = FileHash.sha256(source)
            except FileNotFoundError:
                if not existed:     # what was encrypted can no longer be checked against sha
                    blob.unlink(missing_ok=True)
                raise
            if after == sha:
                return sha, source.stat().st_size
            if not existed:
                blob.unlink()
            log.info("%s file %s changed while it was backed up, again", tree.name, rel)
            sha = after
        raise BackupError(f"{tree.label} {rel} ändert sich während der Sicherung ständig - "
                          f"nicht gesichert, bitte später wiederholen")
