"""Gunnar's release list for bank documents ([freigabe] bankunterlagen_sha256 in regeln/archivquellen.toml):
a listed content passes every bank rule - whole bank folder, mixed bank folder, recognised statement,
statement look-alike, bank export (BankRule), copy - and is named in the preview, the run and the
sidecar; a statement not on the list stays refused, with its copies; a malformed list stops the run.
Invented data only."""
import json
import re
import shutil
from pathlib import Path
from unittest import mock

from PIL import Image

from banking.bank_files import CAMT_HEADER, camt_row, write_sparkasse
from documents.intake.intake_case import IntakeCase
from documents.intake.test_bank_statement_guard import statement
from finanzanalyse.documents.intake.bank_copies import BankCopies
from finanzanalyse.documents.intake.bank_release import BankRelease
from finanzanalyse.documents.intake.bank_rule import BankRule
from finanzanalyse.documents.intake.bank_statement_error import BankStatementError
from finanzanalyse.documents.intake.bank_statement_guard import BankStatementGuard
from finanzanalyse.documents.intake.source_rules import SourceRules

REPO = Path(__file__).resolve().parents[3]
# the committed list, whatever Gunnar has released by now (empty, or entries with comments over several lines)
COMMITTED_LIST = re.compile(r"^bankunterlagen_sha256 = \[[^\]]*\]", re.MULTILINE)


class BankReleaseTest(IntakeCase):
    def released(self, *hashes: str, raw: str | None = None) -> None:
        """the committed rules with this release list, through settings.toml [analysis] regeln"""
        rules = self.tmp / "regeln"
        shutil.copytree(REPO / "regeln", rules)
        path = rules / SourceRules.FILE_NAME
        text = path.read_text(encoding="utf-8")
        self.assertEqual(len(COMMITTED_LIST.findall(text)), 1, "exactly one release list in the committed file")
        entries = raw if raw is not None else "[" + ", ".join(f'"{h}"' for h in hashes) + "]"
        path.write_text(COMMITTED_LIST.sub(lambda _: f"bankunterlagen_sha256 = {entries}", text), encoding="utf-8")
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + f'\n[analysis]\nregeln = "{rules.as_posix()}"\n'.encode())

    def test_a_released_content_passes_every_bank_rule_and_is_named(self):
        bank = self.outside / "bankenscheiße"
        old = statement(bank / "Kontoauszug_2016_03.pdf")             # whole bank folder, recognised, named so
        kept = statement(bank / "Kontoauszug_2016_04.pdf")            # not on the list
        kept.write_bytes(kept.read_bytes() + b"% anders\n")
        copy = self.put(self.outside / "anderswo" / "kopie.pdf", old.read_bytes())
        kept_copy = self.put(self.outside / "zweit" / "kopie_nicht_frei.pdf", kept.read_bytes())
        mixed = self.outside / "kontoauszuege alt"
        mixed.mkdir()
        Image.new("RGB", (60, 80), "white").save(mixed / "scan.jpg", "JPEG")   # mixed folder: not checkable
        export = write_sparkasse(self.outside / "umsaetze.txt", CAMT_HEADER, [camt_row("01.08.2016", "-1,00")])
        self.released(self.sha(old), self.sha(mixed / "scan.jpg").upper(), self.sha(export))
        code, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--dry-run", "--json")
        data = json.loads(out)
        files = {f["quelle"].replace("\\", "/").rsplit("/", 1)[-1]: f for f in data["dateien"]}
        self.assertEqual({n for n, f in files.items() if f["kontoauszug_abgelehnt"]},
                         {"Kontoauszug_2016_04.pdf", "kopie_nicht_frei.pdf"}, "only the listed content is released")
        self.assertIn("Kopie einer Bankunterlage", files["kopie_nicht_frei.pdf"]["grund"])
        released = {p.replace("\\", "/").rsplit("/", 1)[-1] for p in data["freigegebene_bankunterlagen"]}
        # 'anderswo' is walked before the bank folder: the copy leads, the original is its twin
        self.assertEqual(released, {"kopie.pdf", "scan.jpg", "umsaetze.txt"})
        self.assertIsNone(files["scan.jpg"]["gemischter_bankordner"], "its own group, not the mixed folder's")
        self.assertEqual(files["kopie.pdf"]["vorschau"], "neu", "the copy elsewhere: released by its content")
        self.assertEqual(files["Kontoauszug_2016_03.pdf"]["vorschau"], "doppelt im Lauf")
        code, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--dry-run")
        lines = out.splitlines()
        group = next(i for i, line in enumerate(lines) if line.startswith(BankRelease.LABEL))
        self.assertIn("3 Datei(en)", lines[group])
        self.assertEqual(sorted(line.strip().replace("\\", "/").rsplit("/", 1)[-1] for line in lines[group + 1:group + 4]),
                         ["kopie.pdf", "scan.jpg", "umsaetze.txt"], "every file with its path")
        out, _ = self.run_fails("dokumente", "intake", str(self.outside))       # the unlisted ones fail
        self.assertTrue(any(line.startswith(BankRelease.LABEL) for line in out.splitlines()), "named in the run too")
        self.assertEqual(sorted(self.api_names()), ["kopie.pdf", "scan.jpg", "umsaetze.txt"])
        header = self.sidecar(self.sha(old)).header
        self.assertTrue(any(c.startswith(f"# {BankRelease.LABEL}:") for c in header.kommentare), header.kommentare)
        self.assertEqual(len(header.herkunft), 2, "the copy is recorded as a place of the released document")
        self.assertEqual(dict(self.rows("SELECT name, reason FROM document_not_filed")),
                         {"Kontoauszug_2016_04.pdf": "bankunterlage", "kopie_nicht_frei.pdf": "bankunterlage"})

    def test_a_copy_of_a_bank_file_and_of_a_bank_import_file_is_released_by_its_content(self):
        rules = SourceRules(bank_folders=("bank",), released_bank_files=("ab" * 32,))
        banking = mock.Mock()
        banking.import_file_by_sha.return_value = None
        copies = BankCopies(banking)
        copies.note_bank_folder_file("ab" * 32, "bank/a.pdf", self.outside / "bank" / "a.pdf")
        copies.note_bank_folder_file("cd" * 32, "bank/b.pdf", self.outside / "bank" / "b.pdf")
        rule = BankRule(BankStatementGuard(rules), copies)
        rule.check_copy("ab" * 32, "kopie.pdf", self.outside / "kopie.pdf")
        with self.assertRaisesRegex(BankStatementError, "Kopie einer Bankunterlage"):
            rule.check_copy("cd" * 32, "kopie_b.pdf", self.outside / "kopie_b.pdf")
        banking.import_file_by_sha.return_value = {"original_name": "export.csv"}
        rule.check_copy("ab" * 32, "kopie.pdf", self.outside / "kopie.pdf")
        with self.assertRaisesRegex(BankStatementError, "vom Bankimport abgelegten Datei"):
            rule.check_copy("ef" * 32, "x.csv", self.outside / "x.csv")

    def test_a_malformed_or_missing_list_stops_the_run_before_anything_is_sent(self):
        self.drop("brief.txt", "Erfundener Brief.\n")
        self.released(raw='["abc"]')
        code, out, err = self.finanz("dokumente", "intake")
        self.assertNotEqual(code, 0)
        self.assertIn("[freigabe] bankunterlagen_sha256: 'abc' ist keine sha256", out + err)
        self.assertEqual(self.api_names(), [])
        path = self.tmp / "regeln" / SourceRules.FILE_NAME
        path.write_text(path.read_text(encoding="utf-8").replace('bankunterlagen_sha256 = ["abc"]', ""),
                        encoding="utf-8")
        code, out, err = self.finanz("dokumente", "intake")
        self.assertNotEqual(code, 0)
        self.assertIn("[freigabe] bankunterlagen_sha256 fehlt", out + err)
        self.assertEqual(self.api_names(), [])
