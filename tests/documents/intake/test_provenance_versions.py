"""Where a file was found ([[herkunft]], design 'Quellen' 2.1) and text-identical files stored as a
further version without an API call (2.5). Invented data only."""
import datetime as dt
import json

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.intake.intake_case import IntakeCase
from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.transcription.errors import ApiCallError
from support.fake_transcriber import FakeTranscriber

LINES = ["Beispielwerke GmbH, Musterweg 1, 12345 Musterstadt", "Rechnung Nr. R-2026-0815 vom 14.11.2026",
         "Kundennummer K-4711, Vertragskonto 990011", "Position 1: Erfundene Leistung im November 12,34 EUR",
         "Position 2: Erfundene Pauschale fuer Wartung 5,66 EUR", "Summe brutto 18,00 EUR, zahlbar bis 01.12.2026",
         "Bitte geben Sie bei der Zahlung die Rechnungsnummer an. Vielen Dank fuer Ihren Auftrag."]


class ProvenanceTest(IntakeCase):
    def test_each_way_in_records_its_place(self):
        dropped = self.drop("Scan_0012.txt", "Erfundener Scan.\n")
        mtime = Provenance.inbox(dropped).geaendert
        given = self.put(self.outside / "brief.txt", "Erfundener Brief.\n")
        folder = self.data / "inbox" / "mail" / "42"
        pdf = self.pdf(folder / "Rechnung.pdf", "Erfundene Rechnung")
        pdf_sha = self.sha(pdf)
        (folder / "Rechnung.pdf.json").write_text(json.dumps({
            "date": "2026-11-20T10:00:00", "subject": "Ihre Rechnung", "original_name": "Rechnung_2027.pdf",
            "sha256": pdf_sha, "message_id": "abc@beispiel.example",
            "from": "Beispiel Service <service@beispiel.example>", "index_id": 4711}), encoding="utf-8")
        self.run_ok("dokumente", "intake")
        self.run_ok("dokumente", "intake", str(given), str(pdf))
        self.assertEqual(self.sidecar(self.sha(b"Erfundener Scan.\n")).header.herkunft,
                         (Provenance(Provenance.INBOX, pfad="Scan_0012.txt", geaendert=mtime),))
        self.assertEqual(self.sidecar(self.sha(b"Erfundener Brief.\n")).header.herkunft,
                         (Provenance.file(given),))
        mail = self.sidecar(pdf_sha).header.herkunft
        self.assertEqual(len(mail), 1)
        self.assertEqual((mail[0].art, mail[0].message_id, mail[0].anhang, mail[0].mail_id, mail[0].datum),
                         ("mail", "abc@beispiel.example", "Rechnung_2027.pdf", 4711, dt.date(2026, 11, 20)))

    def test_a_duplicate_adds_its_place_once_and_keeps_hand_edits(self):
        first = self.put(self.outside / "a.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake", str(first))
        sha = self.sha(first)
        doc = self.store.find(sha)
        doc.sidecar_path.write_text(doc.sidecar_path.read_text(encoding="utf-8").replace(
            "+++\n", "+++\n# Gunnars Notiz\n", 1), encoding="utf-8")
        second = self.put(self.outside / "kopie" / "b.txt", "Erfundener Brief.\n")
        out = self.run_ok("dokumente", "intake", str(second))
        self.assertIn("ergänzt: Herkunft", out)
        header = self.sidecar(sha).header
        self.assertEqual(header.herkunft, (Provenance.file(first), Provenance.file(second)))
        self.assertIn("# Gunnars Notiz", self.store.find(sha).sidecar_path.read_text(encoding="utf-8"))
        before = self.store.find(sha).sidecar_path.read_bytes()
        out = self.run_ok("dokumente", "intake", str(second))
        self.assertNotIn("ergänzt", out)
        self.assertEqual(self.store.find(sha).sidecar_path.read_bytes(), before, "the same place is not added twice")
        self.assertEqual(self.api_names(), ["a.txt"])

    def test_the_preview_tells_a_twin_of_this_run_from_an_archived_file(self):
        self.put(self.outside / "a.txt", "Erfundener Brief.\n")
        self.put(self.outside / "b.txt", "Erfundener Brief.\n")
        self.put(self.outside / "kaputt.pdf", b"%PDF-1.4 kein echtes pdf")
        out, _ = self.run_fails("dokumente", "intake", str(self.outside), "--dry-run")
        self.assertIn("1 würde(n) gespeichert, 1 doppelt in diesem Lauf, 1 würden scheitern", out)
        self.assertNotIn("schon im Archiv,", out.splitlines()[0])
        self.assertIn("doppelt in diesem Lauf (gleicher Inhalt wie a.txt) - wird als Herkunft vermerkt", out)
        self.assertIn("Archiv bisher: höchstens 0,00 USD", out)
        code, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--dry-run", "--json")
        data = json.loads(out)
        self.assertEqual([f["vorschau"] for f in data["dateien"]], ["neu", "doppelt im Lauf", "würde scheitern"])
        self.assertEqual(data["vorschau"], {"neu": 1, "schon im Archiv": 0, "doppelt im Lauf": 1, "Fassung": 0,
                                            "würde scheitern": 1, "zu lang für einen Aufruf": 0,
                                        "schon bezahlt und gescheitert": 0, "wartet": 0, "ausgelassen": 0})
        self.assertEqual(data["wuerde_scheitern"], 1)
        self.assertEqual(code, 1, "a preview with a file that would fail must not look like success")
        self.assertIn("kaputt.pdf: PDF ist beschädigt", data["dateien"][2]["grund"])

    def test_the_takeover_never_adds_a_place_to_an_existing_sidecar(self):
        given = self.put(self.outside / "a.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake", str(given))
        self.put(self.akten / "_unsortiert" / "a.txt", "Erfundener Brief.\n")
        before = self.store.find(self.sha(given)).sidecar_path.read_bytes()
        self.run_ok("dokumente", "uebernehmen")
        self.assertEqual(self.store.find(self.sha(given)).sidecar_path.read_bytes(), before)


class TextIdenticalTest(IntakeCase):
    def write(self, name: str, shift: float, lines=LINES):
        path = self.outside / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return StatementPdfWriter().write(path, [[(50 + shift, 60 + 20 * i, t) for i, t in enumerate(lines)]])

    def test_a_text_identical_file_becomes_a_version_without_an_api_call(self):
        self.api.default = FakeTranscriber.result(titel="Rechnung November", faellig=dt.date(2026, 12, 1),
                                                  handlungsbedarf="zahlen", tags=("rechnung", "strom"))
        main = self.write("original.pdf", 0)
        self.run_ok("dokumente", "intake", str(main))
        copy = self.write("neu_gedruckt.pdf", 7)
        self.assertNotEqual(self.sha(main), self.sha(copy))
        out = self.run_ok("dokumente", "intake", str(copy), "--tag", "kopie")
        self.assertEqual(self.api_names(), ["original.pdf"], "no second API call")
        self.assertIn(f"Fassung von {self.sha(main)[:8]} (gleicher Text, ohne API)", out)
        m, v = self.sidecar(self.sha(main)).header, self.sidecar(self.sha(copy)).header
        self.assertTrue(m.textabdruck)
        self.assertEqual(v.textabdruck, m.textabdruck)
        self.assertEqual(v.fassung_von, m.id)
        self.assertEqual((v.titel, v.absender, v.datum, v.betrag_cent, v.referenzen),
                         (m.titel, m.absender, m.datum, m.betrag_cent, m.referenzen))
        self.assertEqual(v.tags, ("kopie",), "a pointer only: the main's tags are not copied (state tags per file)")
        self.assertEqual(v.akten, ())
        self.assertEqual((v.faellig, v.handlungsbedarf), (None, ""), "deadlines belong to the main only")
        self.assertEqual((v.transkription.quelle, v.nur_lokal), ("lokal", False))
        self.assertIn("Beispielwerke GmbH", self.sidecar(self.sha(copy)).text)
        self.assertEqual(v.herkunft, (Provenance.file(copy),))

    def test_in_one_run_the_follower_waits_for_its_main(self):
        main, copy = self.write("a.pdf", 0), self.write("b.pdf", 7)
        out = self.run_ok("dokumente", "intake", str(main), str(copy), "--dry-run")
        self.assertIn("würde als Fassung abgelegt (gleicher Text wie a.pdf, ohne API)", out)
        code, out, _ = self.finanz("dokumente", "intake", str(main), str(copy), "--dry-run", "--json")
        files = json.loads(out)["dateien"]
        self.assertEqual([f["vorschau"] for f in files], ["neu", "Fassung"])
        self.assertEqual(files[1]["fassung_von"], self.sha(main))
        self.api.results["a.pdf"] = ApiCallError("a.pdf: Anfrage abgelehnt (400)", status=400)
        out, _ = self.run_fails("dokumente", "intake", str(main), str(copy))
        self.assertIn("wartet auf a.pdf (gleicher Text, nicht abgelegt)", out)
        del self.api.results["a.pdf"]
        self.run_ok("dokumente", "intake", str(main), str(copy))
        self.assertEqual(self.api_names(), ["a.pdf", "a.pdf"])
        self.assertEqual(self.sidecar(self.sha(copy)).header.fassung_von, self.sha(main))

    def test_a_version_of_a_version_points_to_the_main(self):
        main = self.write("a.pdf", 0)
        self.run_ok("dokumente", "intake", str(main))
        self.run_ok("dokumente", "intake", str(self.write("b.pdf", 7)))
        third = self.write("c.pdf", 13)
        self.run_ok("dokumente", "intake", str(third))
        self.assertEqual(self.sidecar(self.sha(third)).header.fassung_von, self.sha(main))
        self.assertEqual(self.api_names(), ["a.pdf"])

    def test_short_texts_and_other_texts_are_no_versions(self):
        self.run_ok("dokumente", "intake", str(self.write("a.pdf", 0, LINES[:1])))
        self.run_ok("dokumente", "intake", str(self.write("b.pdf", 7, LINES[:1])))
        other = LINES[:-1] + ["Ein anderer Schlusssatz, der den Text veraendert und damit ein anderes Papier ist."]
        self.run_ok("dokumente", "intake", str(self.write("c.pdf", 0)), str(self.write("d.pdf", 0, other)))
        self.assertEqual(sorted(self.api_names()), ["a.pdf", "b.pdf", "c.pdf", "d.pdf"])
