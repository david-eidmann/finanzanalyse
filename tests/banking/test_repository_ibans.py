"""BankingRepository.iban_first_seen - the reading question the cards module asks ("since when do the bank files
name this IBAN?") for gueltig_ab of an account card. Invented accounts and IBANs only."""
import unittest

from papierkram.banking.iban import Iban
from papierkram.banking.repository import BankingRepository
from papierkram.db.database import Database
from papierkram.db.migration_runner import MigrationRunner
from support.scratch_dirs import TempDirTestCase

IBAN = Iban.from_german("12345678", "4711")


class IbanFirstSeenTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp / "finanz.db")
        self.addCleanup(self.db.close)
        MigrationRunner(self.db).migrate()
        self.repo = BankingRepository(self.db)
        self.account = self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                                       "VALUES ('Erfundenbank', '4711', 'giro', 'Giro', 'erfundenbank/4711')").lastrowid

    def test_earliest_booking_date_of_the_files_naming_the_iban(self):
        self.repo.note_iban(self.account, IBAN, "2022-03-01", "2022-12-31")
        self.repo.note_iban(self.account, IBAN, "2021-07-15", "2022-01-31")
        self.assertEqual(self.repo.iban_first_seen(IBAN), "2021-07-15")

    def test_unknown_iban_or_no_date(self):
        self.assertIsNone(self.repo.iban_first_seen(IBAN))
        self.repo.note_iban(self.account, IBAN, None, None)
        self.assertIsNone(self.repo.iban_first_seen(IBAN))


if __name__ == "__main__":
    unittest.main()
