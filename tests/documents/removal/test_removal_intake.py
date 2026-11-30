"""A removed file does not come back with the next intake run (it is 'entfernt' on the list 'nicht
aufgenommen', left out on purpose, exit code 0), and the way back (--wiederzulassen) lets the next run
take it again. Invented files, fake transcriber, temp data dir."""
from documents.intake.intake_case import IntakeCase
from finanzanalyse.documents.removal.removal_record import RemovalRecord
from finanzanalyse.core.data_dir import DataDir

LETTER = "Erfundener Brief der Beispielfirma an das Sammelpostfach.\n"


class RemovalIntakeTest(IntakeCase):
    def ok(self, *argv) -> str:
        code, out, err = self.finanz(*argv)
        self.assertEqual(code, 0, out + err)
        return out + err

    def test_removed_file_stays_out_until_readmitted(self):
        self.drop("brief.txt", LETTER)
        self.ok("dokumente", "intake")
        sha = self.sha(LETTER.encode())
        self.assertEqual(self.indexed(), [sha])
        self.ok("dokumente", "entfernen", sha[:8], "--ja", "--grund", "kein eigenes Papier")
        self.assertEqual(self.indexed(), [])
        self.assertEqual(self.store_files(), [RemovalRecord.FILE_NAME])

        again = self.drop("brief_nochmal.txt", LETTER)
        preview = self.ok("dokumente", "intake", "--dry-run", "--ausfuehrlich")
        self.assertIn("bewusst ausgelassen (von Gunnar entfernt)", preview)
        self.assertNotIn("keine Unterlage):", preview)
        out = self.ok("dokumente", "intake")
        self.assertIn("von Gunnar entfernt", out)
        self.assertEqual(self.indexed(), [], "the next run does not bring it back")
        self.assertTrue(again.exists(), "the source stays where it is")
        listed = self.ok("dokumente", "nicht-aufgenommen", "--grund", "entfernt")
        self.assertIn("brief_nochmal.txt", listed)

        self.ok("dokumente", "entfernen", "--wiederzulassen", sha[:8])
        self.assertEqual(RemovalRecord(DataDir(self.data)).blocking(), {})
        self.ok("dokumente", "intake")
        self.assertEqual(self.indexed(), [sha], "after the way back the next run takes it")
        self.assertIn("wieder zugelassen", self.ok("dokumente", "entfernen", "--liste"))
