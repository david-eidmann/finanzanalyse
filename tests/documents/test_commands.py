import hashlib
import io
import json
import unittest

from documents.akten_case import HAUSRAT, STROM, AktenCase
from finanzanalyse.cli.main import Cli
from finanzanalyse.cli.output import Output
from support.fake_keyring import FakeKeyring

TODAY = "2026-11-27"


class AktenCommandsTest(AktenCase):
    """end to end through the CLI against the invented tree of AktenCase"""

    def setUp(self):
        super().setUp()
        self.data = self.tmp / "daten"
        self.keyring = FakeKeyring()
        self.assertEqual(self.finanz("init")[0], 0)
        settings = self.data / "settings.toml"
        root = str(self.root.path).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[akten]\nverzeichnis = "{root}"\n'.encode())

    def finanz(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = Cli(Output(out, err), key_backend=self.keyring).run(["--data-dir", str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()

    def json_of(self, *argv):
        code, out, err = self.finanz(*argv)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_sync_reports_problems(self):
        code, out, err = self.finanz("akten", "sync")
        self.assertEqual(code, 0, err)
        self.assertIn("2 Akten (1 mit akte.toml), 5 Dokumente (davon 1 unsortiert), 6 Probleme", out)
        self.assertIn("Scan 0001.pdf: Schema", out)
        self.assertIn(f"{STROM}: 'finanz akten new {STROM}'", out)

    def test_list_shows_deadlines_and_premium(self):
        rows = {r["akte"]: r for r in self.json_of("akten", "list", "--json", "--stichtag", TODAY)}
        h = rows[HAUSRAT]
        self.assertEqual(h["kuendigung"], {"zum": "2027-03-31", "spaetestens": "2026-12-31", "jederzeit": False})
        self.assertEqual(h["naechste_frist"]["datum"], "2026-12-15")
        self.assertEqual(h["beitrag"]["betrag_cents"], 13050)
        self.assertEqual((h["dokumente"], h["status"]), (3, "aktiv"))
        self.assertFalse(rows[STROM]["akte_toml"])
        code, out, _ = self.finanz("akten", "list", "--stichtag", TODAY)
        self.assertIn("130,50 € jährlich", out)
        self.assertIn("15.12.2026 Sonderkündigung nach Beitragserhöhung", out)
        self.assertIn("31.12.2026 Kündigung zum 31.03.2027", out)
        self.assertIn("Probleme im Aktenbaum", out)

    def test_new_and_add(self):
        code, out, err = self.finanz("akten", "new", "versicherung/neu_beispiel", "--titel", "Neu")
        self.assertEqual(code, 0, err)
        folder = self.root.akte_dir("versicherung/neu_beispiel")
        self.assertTrue((folder / "akte.toml").is_file() and (folder / "notizen.md").is_file())
        self.assertEqual(self.finanz("akten", "new", "versicherung/neu_beispiel")[0], 1)
        self.assertIn("Bereich", self.finanz("akten", "new", "urlaub/x")[2])

        scan = self.tmp / "Scan vom Brief.pdf"
        scan.write_bytes(b"%PDF erfundenes schreiben")
        code, out, err = self.finanz("akten", "add", str(scan), "--akte", HAUSRAT, "--art", "schreiben",
                                     "--datum", "2026-11-15", "--titel", "Beitragserhöhung")
        self.assertEqual(code, 0, err)
        target = self.root.docs_dir(HAUSRAT) / "2026-11-15_schreiben_beitragserhoehung.pdf"
        self.assertEqual(target.read_bytes(), scan.read_bytes())
        self.assertTrue(scan.exists())  # copied, not moved
        code, _, err = self.finanz("akten", "add", str(scan), "--akte", HAUSRAT, "--art", "schreiben",
                                   "--datum", "2026-11-15", "--titel", "nochmal")
        self.assertEqual(code, 1)
        self.assertIn("gleicher Inhalt", err)
        other = self.tmp / "anderer.pdf"
        other.write_bytes(b"%PDF anderer inhalt")
        self.finanz("akten", "add", str(other), "--akte", HAUSRAT, "--art", "schreiben", "--datum", "2026-11-15",
                    "--titel", "Beitragserhöhung", "--verschieben")
        self.assertTrue((self.root.docs_dir(HAUSRAT) / "2026-11-15_schreiben_beitragserhoehung-2.pdf").is_file())
        self.assertFalse(other.exists())
        self.assertIn("--datum fehlt", self.finanz("akten", "add", str(scan), "--akte", HAUSRAT, "--art", "sonstiges",
                                                   "--titel", "x")[2])

    def test_add_from_mail_inbox(self):
        folder = self.data / "inbox" / "mail" / "42"
        folder.mkdir(parents=True)
        pdf = b"%PDF erfundene beitragsrechnung"
        (folder / "Beitragsrechnung_2026.pdf").write_bytes(pdf)
        (folder / "Beitragsrechnung_2026.pdf.json").write_text(json.dumps({
            "index_id": 42, "date": "2026-11-20T10:00:00", "subject": "Ihre Beitragsrechnung",
            "original_name": "Beitragsrechnung_2026.pdf", "sha256": hashlib.sha256(pdf).hexdigest()}), encoding="utf-8")
        code, out, err = self.finanz("akten", "add", "42", "--from-inbox", "--akte", HAUSRAT, "--art", "rechnung")
        self.assertEqual(code, 0, err)
        target = self.root.docs_dir(HAUSRAT) / "2026-11-20_rechnung_beitragsrechnung-2026.pdf"
        self.assertEqual(target.read_bytes(), pdf)
        self.assertFalse(folder.exists())

    def test_add_from_inbox_checks_the_sidecar_hash(self):
        folder = self.data / "inbox" / "mail" / "7"
        folder.mkdir(parents=True)
        (folder / "a.pdf").write_bytes(b"%PDF a")
        (folder / "a.pdf.json").write_text(json.dumps({"date": "2026-01-01", "sha256": "0" * 64}), encoding="utf-8")
        code, _, err = self.finanz("akten", "add", "7/a.pdf", "--from-inbox", "--akte", HAUSRAT, "--art", "rechnung")
        self.assertEqual(code, 1)
        self.assertIn("sha256", err)
        self.assertTrue((folder / "a.pdf").exists())

    def test_missing_list(self):
        items = self.json_of("akten", "missing", "--json", "--stichtag", TODAY)
        self.assertEqual((items[0]["akte_key"], items[0]["what"], items[0]["priority"]), (STROM, "akte.toml fehlt", 100))
        hausrat = [i["what"] for i in items if i["akte_key"] == HAUSRAT]
        self.assertIn("Vertragsbedingungen (AVB/AGB)", hausrat)
        self.assertIn("Beitrag 2023, 2024, 2026", hausrat)
        self.assertIn("Datei 2026-11-15_schreiben_beitragserhoehung.pdf", hausrat)
        self.assertNotIn("Police / Vertrag", hausrat)
        self.assertNotIn("Kündigungsfrist", hausrat)
        self.assertTrue(any(i["akte_key"] is None and "_unsortiert" in i["what"] for i in items))
        self.assertEqual([i["priority"] for i in items], sorted((i["priority"] for i in items), reverse=True))
        code, out, _ = self.finanz("akten", "missing", "--akte", HAUSRAT, "--stichtag", TODAY)
        self.assertIn("wozu:", out)
        self.assertIn("wo:", out)
        self.assertNotIn(STROM, out)


if __name__ == "__main__":
    unittest.main()
