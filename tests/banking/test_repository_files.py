"""BankingRepository.import_file_by_sha - the public question other modules ask of the bank import ("has the
bank import stored this content?"); the documents intake refuses such a file for the API (review M3).
Invented bank files only."""
import hashlib

from banking.bank_files import CAMT_HEADER, camt_row, write_sparkasse
from banking.import_case import ImportCase
from finanzanalyse.banking.repository import BankingRepository


class ImportFileByShaTest(ImportCase):
    def test_an_imported_file_is_found_by_its_content_and_another_is_not(self):
        path = write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00")])
        self.service.import_file(path)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        row = BankingRepository(self.db).import_file_by_sha(sha)
        self.assertIsNotNone(row)
        self.assertEqual(row["original_name"], "umsatz.CSV")
        self.assertIsNone(BankingRepository(self.db).import_file_by_sha(hashlib.sha256(b"anders").hexdigest()))


if __name__ == "__main__":
    import unittest
    unittest.main()
