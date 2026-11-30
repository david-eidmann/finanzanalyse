"""The bank rule protects the bytes (review M3): a copy of a file below a bank folder of the same run - in
any order of the tree - and a file whose content the bank import has stored are refused for the API, on
every route; with --lokal they may still be stored. A file below a bank folder is refused as such before
it is read (MINOR 35). Invented data only."""
import json

from documents.intake.intake_case import IntakeCase
from finanzanalyse.banking.account_identity import AccountIdentity
from finanzanalyse.banking.repository import BankingRepository
from finanzanalyse.db.database import Database

BRIEF = "Erfundenes Schreiben der Beispielbank zum Bauvorhaben.\n"


class BankCopiesTest(IntakeCase):
    def folder_run(self, *extra) -> dict:
        """relative source path -> its JSON entry"""
        _, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--json", *extra)
        root = str(self.outside).replace("\\", "/") + "/"
        return {f["quelle"].replace("\\", "/").replace(root, ""): f for f in json.loads(out)["dateien"]}

    def test_a_copy_outside_the_bank_folder_is_refused_whatever_the_order(self):
        # 'a_haus' is walked before 'bankenscheiße': the copy comes first
        self.put(self.outside / "a_haus" / "plan.txt", BRIEF)
        self.put(self.outside / "bankenscheiße" / "plan.txt", BRIEF)
        self.put(self.outside / "z_haus" / "plan_kopie.txt", BRIEF)
        for extra in (("--dry-run",), ()):
            with self.subTest(run=extra):
                files = self.folder_run(*extra)
                self.assertEqual(sorted(files), ["a_haus/plan.txt", "bankenscheiße/plan.txt", "z_haus/plan_kopie.txt"])
                self.assertTrue(all(f["kontoauszug_abgelehnt"] for f in files.values()), files)
                for copy in ("a_haus/plan.txt", "z_haus/plan_kopie.txt"):
                    self.assertIn("Kopie einer Bankunterlage (gleicher Inhalt wie ", files[copy]["grund"])
        self.assertEqual(self.api_names(), [])
        self.run_ok("dokumente", "intake", str(self.outside / "a_haus"), "--lokal")     # --lokal still stores it
        self.assertEqual(len(self.indexed()), 1)

    def test_an_unreadable_file_in_a_bank_folder_is_refused_as_a_bank_file(self):
        self.put(self.outside / "bankenscheiße" / "kaputt.pdf", b"%PDF-1.4 kein echtes pdf")
        files = self.folder_run("--dry-run")
        self.assertTrue(files["bankenscheiße/kaputt.pdf"]["kontoauszug_abgelehnt"])
        self.assertIn("liegt unter dem Bankordner 'bankenscheiße'", files["bankenscheiße/kaputt.pdf"]["grund"])

    def test_a_file_the_bank_import_stored_is_refused_on_every_route(self):
        dropped = self.drop("unterlage.txt", BRIEF)
        db = Database(self.data / "finanz.db")
        try:
            repo = BankingRepository(db)
            account = repo.insert_account(AccountIdentity("Beispielbank", "4711", "giro"))
            repo.insert_import_file({"sha256": self.sha(dropped), "account_id": account, "format": "erfunden",
                                     "original_name": "Umsaetze_erfunden.txt", "stored_path": "bank/x/u.txt",
                                     "size_bytes": dropped.stat().st_size, "row_count": 0})
        finally:
            db.close()
        elsewhere = self.put(self.outside / "irgendwo.txt", BRIEF)
        for argv in (("dokumente", "intake"), ("dokumente", "intake", str(elsewhere))):
            with self.subTest(argv=argv):
                out, _ = self.run_fails(*argv)
                self.assertIn("Kopie einer vom Bankimport abgelegten Datei (Umsaetze_erfunden.txt)", out)
        self.assertEqual(self.api_names(), [])
        self.assertTrue(dropped.is_file(), "a refused file stays where it is")


if __name__ == "__main__":
    import unittest
    unittest.main()
