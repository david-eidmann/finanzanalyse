"""An initialised data dir with one invented account, one invented bank file, a fake keyring and
a cloud folder below the test's temp dir."""
import sqlite3

from finanzanalyse.backup.backup_service import BackupService
from finanzanalyse.backup.key_store import KeyStore
from finanzanalyse.core.config import Config
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import MigrationRunner
from support.fake_keyring import FakeKeyring
from support.scratch_dirs import TempDirTestCase


def count_accounts(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT count(*) FROM account").fetchone()[0]
    finally:
        con.close()


class BackupFixture(TempDirTestCase):
    """an initialised data dir with one invented account and one invented bank file"""

    def setUp(self):
        super().setUp()
        self.data_dir = DataDir(self.tmp / "daten")
        self.data_dir.create()
        self.cloud = self.tmp / "cloud" / "finanzanalyse"
        self.config = Config(backup_cloud_dir=str(self.cloud), backup_keyring_service="test-svc")
        self.config.save(self.data_dir.settings_path)
        self.db = Database(self.data_dir.db_path)
        # registered before migrating: a failing migration must not leave the file locked
        # (tearDown does not run when setUp fails)
        self.addCleanup(self.db.close)
        MigrationRunner(self.db).migrate()
        self.add_account("4711")
        self.bank_file = self.data_dir.bank / "testbank" / "4711" / "2026-03_umsatz.csv"
        self.bank_file.parent.mkdir(parents=True)
        self.bank_file.write_text("Buchung;Betrag\n01.03.2026;-12,34\n", encoding="utf-8")
        self.keyring = FakeKeyring()
        self.keys = KeyStore("test-svc", backend=self.keyring)
        self.keys.create()
        self.service = BackupService(self.data_dir, self.config, self.keys)

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def add_account(self, number):
        self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                        "VALUES ('Testbank', ?, 'giro', 'Erfunden', ?)", (number, f"testbank/{number}"))
