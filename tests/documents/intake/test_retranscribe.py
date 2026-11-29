"""'finanz dokumente transkribieren': replaces exactly the model-owned fields, keeps what was changed by
hand (tag add, an editor), --alles replaces all, nur_lokal needs --api-erlauben, a failure changes
nothing."""
import datetime as dt
import json

from documents.intake.intake_case import IntakeCase
from finanzanalyse.documents.transcription.errors import TranscriptionRefusedError, TranscriptionTruncatedError
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage
from support.fake_transcriber import FakeTranscriber

NEW = FakeTranscriber.result(titel="Neuer Titel", tags=("vertrag",), zusammenfassung="Neue Zusammenfassung.",
                             absender="Beispiel AG", datum=dt.date(2026, 10, 1), text="Neuer Text.\n",
                             input_tokens=3000, output_tokens=700)


class RetranscribeTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.source = self.put(self.outside / "brief.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake", str(self.source))
        self.sha256 = self.sha(self.source)

    def edit_title(self, title: str):
        doc = self.store.find(self.sha256)
        doc.sidecar.__class__(doc.header.replace(titel=title), doc.text).write(doc.sidecar_path)

    def test_hand_changes_survive(self):
        self.run_ok("dokumente", "tag", "add", self.sha256[:8], "wichtig")
        self.edit_title("Mein Titel")
        self.api.default = NEW
        out = self.run_ok("dokumente", "transkribieren", self.sha256[:8])
        h = self.sidecar(self.sha256).header
        self.assertEqual(h.titel, "Mein Titel")
        self.assertEqual(h.tags, ("rechnung", "wichtig"))
        self.assertEqual((h.zusammenfassung, h.absender, h.datum), ("Neue Zusammenfassung.", "Beispiel AG",
                                                                     dt.date(2026, 10, 1)))
        self.assertEqual(self.sidecar(self.sha256).text, "Neuer Text.\n")
        self.assertIn("behalten (von Hand gesetzt): titel, tags - mit --alles auch ersetzen", out)
        self.assertIn("Kosten: 3000 Eingabe- und 700 Ausgabe-Tokens, geschätzt 0.01 USD (claude-sonnet-5-5).", out)
        self.assertEqual(self.api.requests[-1].hints.title, "Mein Titel")
        self.assertEqual(self.store.find(self.sha256).file_name.split("_")[0], "2026-11-14", "the name never changes")
        # the kept fields stay hand-set, the replaced ones are model-owned again
        owned = self.sidecar(self.sha256).model_owned_fields()
        self.assertNotIn("titel", owned)
        self.assertIn("zusammenfassung", owned)
        self.assertEqual(self.indexed(), [self.sha256])
        row = self.rows("SELECT title, summary FROM document")[0]
        self.assertEqual(row, ("Mein Titel", "Neue Zusammenfassung."))

    def test_the_old_date_is_a_hint_even_when_model_owned(self):
        old = self.sidecar(self.sha256).header.datum
        self.assertIsNotNone(old)
        self.assertIn("datum", self.sidecar(self.sha256).model_owned_fields())
        self.api.default = NEW
        self.run_ok("dokumente", "transkribieren", self.sha256[:8])
        self.assertEqual(self.api.requests[-1].hints.date, old)

    def test_alles_replaces_everything(self):
        self.edit_title("Mein Titel")
        self.api.default = NEW
        data = json.loads(self.run_ok("dokumente", "transkribieren", self.sha256[:8], "--alles", "--json"))
        self.assertEqual(data["behalten"], [])
        self.assertEqual(self.sidecar(self.sha256).header.titel, "Neuer Titel")

    def test_failure_leaves_the_sidecar_untouched(self):
        before = self.store.find(self.sha256).sidecar_path.read_bytes()
        self.api.default = TranscriptionRefusedError("brief: abgelehnt")
        _, err = self.run_fails("dokumente", "transkribieren", self.sha256[:8])
        self.assertIn("abgelehnt", err)
        self.assertEqual(self.store.find(self.sha256).sidecar_path.read_bytes(), before)

    def test_a_failed_paid_call_shows_its_cost(self):
        usage = TranscriptionUsage("claude-sonnet-5-5", 9000, 64000)
        self.api.default = TranscriptionTruncatedError("brief.txt: Grenze erreicht").with_usage(usage)
        out, err = self.run_fails("dokumente", "transkribieren", self.sha256[:8])
        self.assertIn("Grenze erreicht", err)
        self.assertIn(f"Kosten des fehlgeschlagenen Aufrufs: {usage.cost_text()}.", out)
        self.assertIn("9000 Eingabe- und 64000 Ausgabe-Tokens, geschätzt", out)
        out, _ = self.run_fails("dokumente", "transkribieren", self.sha256[:8], "--json")
        data = json.loads(out)
        self.assertEqual((data["input_tokens"], data["output_tokens"]), (9000, 64000))
        self.assertIn("Grenze erreicht", data["fehler"])

    def test_nur_lokal_needs_api_erlauben(self):
        secret = self.put(self.outside / "geheim.txt", "Erfundenes Geheimnis.\n")
        self.run_ok("dokumente", "intake", str(secret), "--lokal")
        sha = self.sha(secret)
        before = len(self.api.requests)
        _, err = self.run_fails("dokumente", "transkribieren", sha[:8])
        self.assertIn("nur lokal abgelegt", err)
        self.assertEqual(len(self.api.requests), before, "nothing sent")
        self.run_ok("dokumente", "transkribieren", sha[:8], "--api-erlauben")
        self.assertEqual(self.api_names()[-1], self.store.find(sha).file_name)
        self.assertTrue(self.sidecar(sha).header.nur_lokal, "the flag stays: Gunnar's decision")


if __name__ == "__main__":
    import unittest
    unittest.main()
