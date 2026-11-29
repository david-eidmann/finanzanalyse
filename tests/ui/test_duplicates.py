"""/api/dubletten and the DuplicatesJob: empty until started, one job at a time, progress, result with the pair
ordered by the documents module's main rule, 'veraltet' after an index change, failure and cancel."""
import datetime as dt
import threading
import time
import unittest
from unittest import mock

from documents.versions.versions_case import DIGITAL_FP, invoice
from finanzanalyse.documents.versions.version_listing import VersionListing
from finanzanalyse.documents.versions.version_report import VersionReport
from finanzanalyse.ui.duplicates_job import DuplicatesJob
from ui.ui_case import UiCase


class DuplicatesTest(UiCase):
    def setUp(self):
        super().setUp()
        day = dt.date(2026, 10, 1)
        text = invoice("R-2026-1001", "01.10.2026", "01.09.2026 - 30.09.2026")
        # the scan comes first (earlier eingang) - the born-digital file must still become 'a' (the main)
        self.scan = self.put(b"%PDF scan erfunden", slug="rechnung-scan", name="Scan_0007.pdf", datum=day,
                             absender="Beispielwerke GmbH", titel="Rechnung R-2026-1001", betrag_cent=4250,
                             eingang=dt.date(2026, 10, 6), text=text + "\nEINGEGANGEN 05.10.2026\n")
        self.digital = self.put(b"%PDF digital erfunden", slug="rechnung", name="Rechnung_1001.pdf", datum=day,
                                absender="Beispielwerke GmbH", titel="Rechnung R-2026-1001", betrag_cent=4250,
                                eingang=dt.date(2026, 10, 8), textabdruck=DIGITAL_FP, text=text)
        self.main = self.put(b"%PDF haupt", slug="haupt", name="Haupt.pdf", titel="Vertrag", text="Vertrag Haupt")
        self.version = self.put(b"%PDF fassung", slug="fassung", name="Fassung.pdf", titel="Vertrag Kopie",
                                fassung_von=self.main.sha256, text="Vertrag Kopie")
        self.index().refresh()

    def wait_for(self, status: str, timeout: float = 20.0) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            data = self.get_json("/api/dubletten")
            if data["status"] == status:
                return data
            time.sleep(0.05)
        self.fail(f"status {status} not reached: {data}")

    def get_json(self, path):
        import json
        status, _, body = self.request(path)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_empty_until_started_then_a_real_result(self):
        self.start_server()
        data = self.get_json("/api/dubletten")
        self.assertEqual((data["status"], data["ergebnis"], data["fortschritt"], data["veraltet"]),
                         ("leer", None, None, False))
        self.assertEqual(self.get_json("/api/dubletten")["status"], "leer", "never started by /api/dubletten")
        self.assertEqual([(g["hauptdokument"]["id"], [f["id"] for f in g["fassungen"]]) for g in data["gruppen"]],
                         [(self.main.sha256, [self.version.sha256])])
        self.assertEqual(data["ungueltig"], [])
        started = self.get_json("/api/dubletten/berechnen")
        self.assertIn(started["status"], ("laeuft", "fertig"))
        done = self.wait_for("fertig")
        self.assertIsNotNone(done["gestartet"])
        self.assertIsNotNone(done["fertig"])
        self.assertIsInstance(done["dauer_s"], float)
        result = done["ergebnis"]
        self.assertEqual(result["dokumente"], 4)
        self.assertGreaterEqual(result["paare_geprueft"], 1)
        pair = next(p for p in result["paare"] if {p["a"]["id"], p["b"]["id"]} == {self.scan.sha256, self.digital.sha256})
        self.assertEqual((pair["a"]["id"], pair["b"]["id"]), (self.digital.sha256, self.scan.sha256),
                         "the born-digital file is the main (MainChoice)")
        self.assertIn(pair["art"], ("sicher", "moeglich"))
        self.assertEqual(pair["schluessel"], f"{self.digital.sha256}-{self.scan.sha256}")
        self.assertEqual(pair["befehle"]["verknuepfen"],
                         f"finanz dokumente dubletten verknuepfen {self.digital.sha256[:8]} {self.scan.sha256[:8]}")
        self.assertTrue(pair["befehle"]["trennen"].startswith("finanz dokumente dubletten trennen "))
        self.assertTrue(pair["grund"])
        self.assertFalse(done["veraltet"])
        # the index changes: the result is outdated
        self.put(b"%PDF neu", slug="neu", name="Neu.pdf", text="ganz neu")
        self.index().refresh()
        self.assertTrue(self.get_json("/api/dubletten")["veraltet"])

    def test_one_job_at_a_time_with_progress(self):
        release = threading.Event()
        calls = []

        def report(listing, progress=None):
            calls.append(1)
            progress(3, None)
            progress(1, 4)
            release.wait(10)
            progress(4, 4)
            return VersionReport(dry_run=True)
        with mock.patch.object(VersionListing, "report", report):
            self.start_server()
            first = self.get_json("/api/dubletten/berechnen")
            self.assertEqual(first["status"], "laeuft")
            deadline = time.monotonic() + 5
            while self.get_json("/api/dubletten")["fortschritt"]["gesamt"] is None and time.monotonic() < deadline:
                time.sleep(0.02)
            running = self.get_json("/api/dubletten/berechnen")
            self.assertEqual(running["status"], "laeuft")
            self.assertEqual(running["gestartet"], first["gestartet"])
            self.assertEqual(running["fortschritt"], {"erledigt": 1, "gesamt": 4, "text": "1 von 4 Texten verglichen"})
            release.set()
            done = self.wait_for("fertig")
        self.assertEqual(len(calls), 1, "the second request did not start a second job")
        self.assertEqual(done["ergebnis"], {"dokumente": 0, "paare_geprueft": 0, "texte_verglichen": 0, "paare": []})
        self.assertIsNone(done["fortschritt"])

    def test_failure_is_a_german_text_without_traceback(self):
        with mock.patch.object(VersionListing, "report", side_effect=RuntimeError("geheim C:/intern")), \
                self.assertLogs("finanzanalyse.ui", "ERROR"):
            self.start_server()
            self.get_json("/api/dubletten/berechnen")
            data = self.wait_for("fehler")
        self.assertIn("Log", data["fehler"])
        self.assertNotIn("geheim", data["fehler"])
        self.assertIsNone(data["ergebnis"])

    def test_cancel_when_the_server_stops(self):
        entered = threading.Event()

        def report(listing, progress=None):
            entered.set()
            while True:
                progress(1, 10)
                time.sleep(0.01)
        with mock.patch.object(VersionListing, "report", report):
            self.start_server()
            self.get_json("/api/dubletten/berechnen")
            self.assertTrue(entered.wait(5))
            job = self.services.duplicates
            job.cancel()
            self.assertFalse(job._thread.is_alive())
            self.assertEqual(job.state.status, DuplicatesJob.FAILED)
            self.assertEqual(job.state.error, DuplicatesJob.CANCELLED_TEXT)
            self.assertFalse(job.start(), "no new job after the stop")


if __name__ == "__main__":
    unittest.main()
