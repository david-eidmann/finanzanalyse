"""Names and places of every backup file - the single source for writer, rotation, verify and
restore.

Local (<data dir>/backups, plain):
    finanz-YYYY-MM-DD.db, settings-YYYY-MM-DD.toml,
    state-YYYY-MM-DD.toml                                    daily, rotated (older backups have no state)
    finanz-before-migration-YYYYMMDD-HHMMSS.db               before a schema migration
    finanz-before-restore-YYYYMMDD-HHMMSS.db                 before a restore overwrites the DB
    finanz-before-damaged-YYYYMMDD-HHMMSS.db[-wal]           byte copy of an unreadable DB a restore replaced
Cloud (<cloud_dir>, only age-encrypted files plus the public key):
    recipient.txt                                            public age key the files are for
    cloud_id.txt                                             identity of the folder (state.toml [backup] cloud_id)
    db/finanz-YYYY-MM-DD.db.age, db/settings-YYYY-MM-DD.toml.age, db/state-…toml.age   daily, rotated
    <tree>/<sha256>.age                                      each content of a mirrored tree once, opaque name
    <tree>_manifest.json.age                                 relative path -> sha256 (TreeManifest)
        trees (MirroredTree): bank (daten/bank), dokumente (daten/dokumente), karten (daten/karten),
        mail_entwuerfe (daten/mail_entwuerfe)
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from .mirrored_tree import MirroredTree


class BackupLayout:
    AGE = ".age"
    DB_DAILY = re.compile(r"^finanz-(\d{4}-\d{2}-\d{2})\.db(?:\.age)?$")
    SETTINGS_DAILY = re.compile(r"^settings-(\d{4}-\d{2}-\d{2})\.toml(?:\.age)?$")
    STATE_DAILY = re.compile(r"^state-(\d{4}-\d{2}-\d{2})\.toml(?:\.age)?$")
    DAILY_PATTERNS = (DB_DAILY, SETTINGS_DAILY, STATE_DAILY)
    BEFORE_MIGRATION = re.compile(r"^finanz-before-migration-\d{8}-\d{6}\.db$")
    BEFORE_RESTORE = re.compile(r"^finanz-before-restore-\d{8}-\d{6}\.db$")

    def __init__(self, local_dir: Path, cloud_dir: Path | None):
        self.local_dir = Path(local_dir)
        self.cloud_dir = Path(cloud_dir) if cloud_dir else None

    # --- names -------------------------------------------------------------------------
    @staticmethod
    def db_name(day: datetime.date) -> str:
        return f"finanz-{day:%Y-%m-%d}.db"

    @staticmethod
    def settings_name(day: datetime.date) -> str:
        return f"settings-{day:%Y-%m-%d}.toml"

    @staticmethod
    def state_name(day: datetime.date) -> str:
        return f"state-{day:%Y-%m-%d}.toml"

    @staticmethod
    def stamped_name(kind: str, now: datetime.datetime) -> str:
        """kind: 'migration' or 'restore'"""
        return f"finanz-before-{kind}-{now:%Y%m%d-%H%M%S}.db"

    # --- cloud places ------------------------------------------------------------------
    def _cloud(self) -> Path:
        if self.cloud_dir is None:
            raise ValueError("no cloud dir configured")
        return self.cloud_dir

    @property
    def cloud_db_dir(self) -> Path:
        return self._cloud() / "db"

    def cloud_tree_dir(self, tree: MirroredTree) -> Path:
        return self._cloud() / tree.name

    def cloud_tree_manifest(self, tree: MirroredTree) -> Path:
        return self._cloud() / tree.manifest_name

    @property
    def cloud_recipient(self) -> Path:
        return self._cloud() / "recipient.txt"

    @property
    def cloud_marker(self) -> Path:
        return self._cloud() / "cloud_id.txt"

    def cloud_tree_blob(self, tree: MirroredTree, sha256: str) -> Path:
        return self.cloud_tree_dir(tree) / f"{sha256}{self.AGE}"

    # --- lookup ------------------------------------------------------------------------
    @classmethod
    def daily_files(cls, folder: Path, pattern: re.Pattern) -> list[tuple[datetime.date, Path]]:
        """(day, path) of the daily files in folder matching pattern, newest first"""
        found = []
        if not Path(folder).is_dir():
            return found
        for p in Path(folder).iterdir():
            m = pattern.match(p.name)
            if m:
                try:
                    found.append((datetime.date.fromisoformat(m.group(1)), p))
                except ValueError:
                    continue  # a name like finanz-2026-02-30.db is not ours
        found.sort(key=lambda t: (t[0], t[1].name), reverse=True)
        return found

    def newest_local_db(self) -> Path | None:
        files = self.daily_files(self.local_dir, self.DB_DAILY)
        return files[0][1] if files else None

    def newest_cloud_db(self) -> Path | None:
        files = self.daily_files(self.cloud_db_dir, self.DB_DAILY)
        return files[0][1] if files else None
