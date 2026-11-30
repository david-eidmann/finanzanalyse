"""'papierkram akten add' through the intake: Akte, <art> as tag, --datum/--titel as hand-set presets,
copy vs. --verschieben, mail extracts (--from-inbox), duplicates."""
import datetime as dt
import hashlib
import json

from documents.intake.intake_case import IntakeCase

HAUSRAT = "versicherung/hausrat_beispiel"


class AktenAddTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.akte(HAUSRAT)

    def test_add_with_presets(self):
        scan = self.put(self.outside / "Scan vom Brief.txt", "Erfundenes Schreiben.\n")
        out = self.run_ok("akten", "add", str(scan), "--akte", HAUSRAT, "--art", "schreiben", "--datum", "2026-11-15",
                          "--titel", "Beitragserhöhung")
        self.assertTrue(scan.exists(), "copied, not moved")
        sidecar = self.sidecar(self.sha(scan))
        h = sidecar.header
        self.assertEqual((h.akten, h.datum, h.titel), ((HAUSRAT,), dt.date(2026, 11, 15), "Beitragserhöhung"))
        self.assertIn("schreiben", h.tags)
        self.assertTrue({"titel", "datum", "tags"}.isdisjoint(sidecar.model_owned_fields()))
        self.assertTrue(self.store.find(self.sha(scan)).file_name.startswith("2026-11-15_beitragserhoehung_"))
        self.assertEqual(self.api.requests[0].hints.title, "Beitragserhöhung")
        self.assertIn("Akten: " + HAUSRAT, out)
        out = self.run_ok("akten", "add", str(scan), "--akte", HAUSRAT, "--art", "police")
        self.assertIn("schon im Archiv", out)
        self.assertIn("ergänzt: police", out)
        self.assertEqual(len(self.api.requests), 1)

    def test_move_unsorted_and_errors(self):
        other = self.put(self.outside / "anderer.txt", "Anderer Inhalt.\n")
        self.run_ok("akten", "add", str(other), "--akte", "_unsortiert", "--verschieben")
        self.assertFalse(other.exists())
        self.assertEqual(len(self.indexed()), 1)
        h = self.sidecar(self.indexed()[0]).header
        self.assertEqual(h.akten, ())
        self.assertIn("gibt es nicht", self.run_fails("akten", "add", str(other), "--akte", "haus/fehlt")[1])
        self.assertIn("Bereich", self.run_fails("akten", "add", str(other), "--akte", "urlaub/x")[1])
        self.assertIn("--datum", self.run_fails("akten", "add", str(other), "--akte", HAUSRAT, "--datum", "15.11.")[1])

    def test_from_mail_inbox(self):
        folder = self.data / "inbox" / "mail" / "42"
        pdf = self.put(folder / "Beitragsrechnung_2026.txt", "Erfundene Beitragsrechnung.\n")
        (folder / "Beitragsrechnung_2026.txt.json").write_text(json.dumps({
            "index_id": 42, "date": "2026-11-20T10:00:00", "subject": "Ihre Beitragsrechnung",
            "original_name": "Beitragsrechnung_2026.txt", "sha256": self.sha(pdf)}), encoding="utf-8")
        self.run_ok("akten", "add", "42", "--from-inbox", "--akte", HAUSRAT, "--art", "rechnung")
        self.assertFalse(folder.exists())
        h = self.sidecar(hashlib.sha256(b"Erfundene Beitragsrechnung.\n").hexdigest()).header
        self.assertEqual((h.akten, h.original), ((HAUSRAT,), "Beitragsrechnung_2026.txt"))
        self.assertEqual(self.api.requests[0].hints.date, dt.date(2026, 11, 20))

    def test_from_inbox_checks_the_json_hash(self):
        folder = self.data / "inbox" / "mail" / "7"
        a = self.put(folder / "a.txt", "A.\n")
        (folder / "a.txt.json").write_text(json.dumps({"date": "2026-01-01", "sha256": "0" * 64}), encoding="utf-8")
        _, err = self.run_fails("akten", "add", "7/a.txt", "--from-inbox", "--akte", HAUSRAT)
        self.assertIn("sha256", err)
        self.assertTrue(a.exists())
        self.assertEqual(self.store_files(), [])

    def test_lokal(self):
        scan = self.put(self.outside / "geheim.txt", "Geheim.\n")
        self.run_ok("akten", "add", str(scan), "--akte", HAUSRAT, "--lokal")
        self.assertEqual(self.api.requests, [])
        self.assertTrue(self.sidecar(self.sha(scan)).header.nur_lokal)


if __name__ == "__main__":
    import unittest
    unittest.main()
