"""What a command gets: data dir, settings, database, backup service, output - each created on
first use. The database is opened with all pending migrations applied; before a migration
touches an existing database a safety snapshot is taken (BackupService.safety_snapshot)."""
from __future__ import annotations

import logging

from .backup.backup_result import BackupResult
from .backup.backup_service import BackupService
from .backup.key_store import KeyStore
from .cli.output import Output
from .core.config import Config
from .core.data_dir import DataDir
from .db.database import Database
from .db.migration_runner import MigrationRunner

log = logging.getLogger("finanzanalyse.context")


class AppContext:
    def __init__(self, data_dir: DataDir, output: Output | None = None, key_backend=None):
        self.data_dir = data_dir
        self.output = output or Output()
        self._key_backend = key_backend  # tests pass a fake keyring
        self._config: Config | None = None
        self._database: Database | None = None
        self._backup: BackupService | None = None

    @property
    def config(self) -> Config:
        """settings.toml if it exists, else the defaults (nothing is written)"""
        if self._config is None:
            path = self.data_dir.settings_path
            self._config = Config.load(path) if path.exists() else Config()
        return self._config

    def reload_config(self) -> Config:
        self._config = None
        self._backup = None
        return self.config

    @property
    def database(self) -> Database:
        """the migrated database; requires an initialised data dir"""
        if self._database is None:
            self.data_dir.require_initialized()
            self._database = self.open_database()
        return self._database

    def open_database(self) -> Database:
        """open (or create) finanz.db and apply pending migrations"""
        db = Database(self.data_dir.db_path)
        try:
            runner = MigrationRunner(db, before_apply=self._before_migration)
            applied = runner.migrate()
            if applied:
                log.info("applied migrations: %s", ", ".join(m.filename for m in applied))
        except BaseException:
            db.close()
            raise
        self._database = db
        return db

    def _before_migration(self, pending) -> None:
        saved = self.backup.safety_snapshot("migration")
        self.output.info(f"Gunnar, vor {len(pending)} Schema-Änderung(en) wurde die Datenbank "
                         f"gesichert: {saved.name}")

    @property
    def key_store(self) -> KeyStore:
        return KeyStore(self.config.backup_keyring_service, backend=self._key_backend)

    @property
    def backup(self) -> BackupService:
        if self._backup is None:
            self._backup = BackupService(self.data_dir, self.config, self.key_store)
        return self._backup

    def backup_if_due(self) -> BackupResult | None:
        """for importers, after the import is committed: runs the backup when the last one is
        older than [backup] auto_after_hours and tells Gunnar about every target that failed
        (offline cloud drive, missing key) - the import itself stays successful"""
        result = self.backup.run_if_due()
        if result is not None:
            for line in result.complaints():
                self.output.warn(f"Sicherung {line}")
        return result

    def close(self) -> None:
        if self._database is not None:
            self._database.close()
            self._database = None
