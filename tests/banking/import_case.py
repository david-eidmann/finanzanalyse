"""TestCase with an initialised data dir, a migrated database and an ImportService."""
from banking.fake_statement_importer import CatalogWithStatements
from finanzanalyse.banking.import_service import ImportService
from finanzanalyse.core.config import Config
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import MigrationRunner
from support.scratch_dirs import TempDirTestCase

CONTENT = ("booking_date", "amount_cents", "value_date", "value_date_raw", "booking_text", "purpose",
           "counterparty_name", "counterparty_iban", "counterparty_bic", "bank_category", "source", "dedup_key")


class ImportCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.data_dir = DataDir(self.tmp / "daten")
        self.data_dir.create()
        Config().save(self.data_dir.settings_path)
        self.files = self.tmp / "dateien"
        self.files.mkdir()
        self.open()

    def open(self):
        self.db = Database(self.data_dir.db_path)
        MigrationRunner(self.db).migrate()
        self.service = ImportService(self.db, self.data_dir, CatalogWithStatements())

    def reset(self):
        """an empty database and archive (for the same files in another order)"""
        self.db.close()
        for path in (self.data_dir.db_path, self.data_dir.root / "finanz.db-wal", self.data_dir.root / "finanz.db-shm"):
            if path.exists():
                path.unlink()
        for path in sorted(self.data_dir.bank.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        self.open()

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def bookings(self):
        """the booking set as comparable tuples"""
        return sorted((tuple(r) for r in self.db.query(f"SELECT {', '.join(CONTENT)} FROM bank_transaction")),
                      key=lambda row: [(v is None, "" if v is None else v) for v in row])

    def count(self, table):
        return self.db.query_one(f"SELECT count(*) FROM {table}")[0]
