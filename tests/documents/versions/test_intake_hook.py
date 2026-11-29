"""The end of a real intake run only lists what a stored file may be a version of (VersionLinker.
after_intake) - it never links and writes no sidecar; 'Zu tun' names what the stored file carries; a
failure of the check costs a report line, never the run's report."""
import datetime as dt
import io
import json
import sqlite3
from unittest import mock

from PIL import Image

from finanzanalyse.documents.versions.version_matcher import VersionMatcher
from documents.intake.intake_case import IntakeCase
from documents.versions.versions_case import invoice
from support.fake_transcriber import FakeTranscriber


class IntakeHookTest(IntakeCase):
    @staticmethod
    def result(text: str, refs):
        return FakeTranscriber.result(text=text, datum=dt.date(2026, 10, 1), absender="Beispielwerke GmbH",
                                      titel="Rechnung", betrag_cent=4250, faellig=dt.date(2026, 12, 20),
                                      referenzen=refs, tags=("rechnung",))

    @staticmethod
    def png() -> bytes:
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
        return buffer.getvalue()

    def intake(self) -> dict:
        code, out, err = self.finanz("dokumente", "intake", "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_scan_after_its_digital_original_is_listed_not_linked(self):
        digital_text = invoice("R-2026-1001", "01.10.2026", "September")
        layer = digital_text.replace("<!-- Seite 1 -->", "")
        scan_text = invoice("R-2026-1001", "01.10.2026", "September", stamp="EINGEGANGEN 05.10.2026", misread=True,
                            wrap=True)
        self.api.results["rechnung.txt"] = self.result(digital_text, (("Kundennummer", "K-000123"),
                                                                      ("Rechnungsnummer", "R-2026-1001")))
        self.api.results["scan.png"] = self.result(scan_text, (("Kundennummer", "K-000123"),))
        self.drop("rechnung.txt", layer)
        first = self.intake()
        self.assertEqual(first["fassungen"]["verknuepft"], [])
        self.assertEqual(len(first["zu_tun"]), 1)
        sidecars = {p: p.read_bytes() for p in self.data.rglob("dokumente/*/*.md")}
        self.drop("scan.png", self.png())
        second = self.intake()
        self.assertEqual(second["fassungen"]["verknuepft"], [], "an intake never links")
        pending = second["fassungen"]["sicher_noch_nicht_verknuepft"]
        self.assertEqual([set(p["dokumente"]) for p in pending], [{self.sha(layer.encode()), self.sha(self.png())}])
        self.assertEqual({p: p.read_bytes() for p in sidecars}, sidecars, "no archived sidecar was written")
        self.assertEqual(len(second["zu_tun"]), 1, "the stored scan's own payment is named")
        code, out, _ = self.finanz("dokumente", "fristen", "--json", "--stichtag", "2026-11-29")
        self.assertEqual(len(json.loads(out)), 2, "not linked: two files, two entries")
        code, out, err = self.finanz("dokumente", "dubletten", "suchen")
        self.assertEqual(code, 0, err)
        code, out, _ = self.finanz("dokumente", "fristen", "--json", "--stichtag", "2026-11-29")
        self.assertEqual(len(json.loads(out)), 1, "linked by 'dubletten suchen': the paper once")

    def test_a_failing_check_keeps_the_report(self):
        self.api.results["a.txt"] = self.result(invoice("R-1", "01.10.2026", "S"), (("Rechnungsnummer", "R-1"),))
        self.drop("a.txt", invoice("R-1", "01.10.2026", "S").replace("<!-- Seite 1 -->", ""))
        with mock.patch.object(VersionMatcher, "verdicts", side_effect=sqlite3.OperationalError("database is locked")):
            report = self.intake()
        self.assertEqual([f["status"] for f in report["dateien"]], ["gespeichert"])
        self.assertIn("Prüfung auf Fassungen fehlgeschlagen", report["fassungen"]["fehlgeschlagen"][0])

    def test_dry_run_and_runs_without_stored_files_link_nothing(self):
        self.drop("a.txt", "Erfundene Notiz.\n")
        code, out, err = self.finanz("dokumente", "intake", "--dry-run", "--json")
        self.assertEqual(code, 0, err)
        self.assertIsNone(json.loads(out)["fassungen"])
