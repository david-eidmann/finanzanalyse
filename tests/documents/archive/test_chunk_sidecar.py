"""The sidecar keys of the scan stack: bereich, bereich_text, bereich_offen, scan_hinweis and the provenance
art scan - canonical round trips (byte-identical), an older sidecar untouched, strict reading with file
and key, the rule 'offen never together with a label'."""
import datetime as dt

from documents.archive.archive_case import full_header
from documents.archive.test_sidecar import GOOD, SHA
from papierkram.documents.archive.document_header import DocumentHeader
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.documents_error import DocumentsError
from papierkram.documents.archive.sidecar import Sidecar
from papierkram.documents.archive.sidecar_error import SidecarError
from support.scratch_dirs import TempDirTestCase

WITH_CHUNK = f"""+++
id = "{SHA}"
original = "Scan-Stapel D1.pdf"
eingang = 2026-12-02
absender = ""
titel = "Brief"
zusammenfassung = ""
tags = []
akten = []
bereich = "V1"
bereich_text = "Vogler \\"Ordner\\""
frist_text = ""
handlungsbedarf = ""
seiten = 3
scan_hinweis = "Seite 2 fehlt vermutlich"

[[herkunft]]
art = "scan"
pfad = "Scan2026-12-01_101500.pdf"
seiten = "3-4,7"
geaendert = 2026-12-01T10:15:00

[[herkunft]]
art = "scan"
pfad = "Scan2026-12-01_102000.pdf"
seiten = "1"

[transkription]
quelle = "lokal"
modell = ""
prompt_version = 0
datum = 2026-12-02
input_tokens = 0
output_tokens = 0
+++

Hallo.
"""


class ChunkSidecarTest(TempDirTestCase):
    def write_read(self, text: str) -> Sidecar:
        path = self.tmp / "s.md"
        path.write_bytes(text.encode("utf-8"))
        return Sidecar.read(path)

    def test_hand_written_canonical_file_survives_read_write(self):
        path = self.tmp / "a.md"
        path.write_bytes(WITH_CHUNK.encode("utf-8"))
        sidecar = Sidecar.read(path)
        h = sidecar.header
        self.assertEqual((h.bereich, h.bereich_text, h.bereich_offen, h.scan_hinweis),
                         ("V1", 'Vogler "Ordner"', False, "Seite 2 fehlt vermutlich"))
        self.assertEqual([(p.art, p.pfad, p.seiten) for p in h.herkunft],
                         [("scan", "Scan2026-12-01_101500.pdf", "3-4,7"), ("scan", "Scan2026-12-01_102000.pdf", "1")])
        self.assertEqual(h.herkunft[0].geaendert, dt.datetime(2026, 12, 1, 10, 15))
        sidecar.write(path)
        self.assertEqual(path.read_bytes().decode("utf-8"), WITH_CHUNK)

    def test_older_sidecar_without_the_keys_stays_byte_identical(self):
        path = self.tmp / "old.md"
        path.write_bytes(GOOD.encode("utf-8"))
        sidecar = Sidecar.read(path)
        h = sidecar.header
        self.assertEqual((h.bereich, h.bereich_text, h.bereich_offen, h.scan_hinweis), ("", "", False, ""))
        sidecar.write(path)
        self.assertEqual(path.read_bytes().decode("utf-8"), GOOD)

    def test_full_header_with_all_keys_is_canonical(self):
        header = full_header(b"%PDF x").replace(
            bereich="B1", bereich_text="Bank", scan_hinweis="Gruppierung unsicher",
            herkunft=(Provenance.scan("Scan.pdf", "2", dt.datetime(2026, 12, 1, 9, 0, 0, 1234)),))
        path = self.tmp / "f.md"
        Sidecar(header, "Text\n").write(path)
        first = path.read_bytes()
        again = Sidecar.read(path)
        self.assertEqual(again.header, header.replace(herkunft=(Provenance.scan("Scan.pdf", "2",
                                                                                dt.datetime(2026, 12, 1, 9)),)))
        again.write(path)
        self.assertEqual(path.read_bytes(), first)
        text = first.decode("utf-8")
        order = [text.index(k) for k in ("\nakten =", "\nbereich = ", "\nbereich_text =", "\nbetrag_cent =",
                                         "\nseiten = 3", "\nscan_hinweis =", "\nnur_lokal =", "\n[[herkunft]]")]
        self.assertEqual(order, sorted(order), "canonical key order")
        self.assertNotIn("bereich_offen", text)

    def test_open_is_written_only_when_true(self):
        header = full_header(b"%PDF y").replace(bereich_offen=True)
        path = self.tmp / "o.md"
        Sidecar(header, "").write(path)
        text = path.read_text(encoding="utf-8")
        self.assertIn("\nakten = [\"haus/beispiel_strom\"]\nbereich_offen = true\nbetrag_cent", text)
        self.assertTrue(Sidecar.read(path).header.bereich_offen)

    def test_strict_errors_name_file_and_key(self):
        cases = [
            ("bereich = 1\n", "'bereich': Text erwartet"),
            ("bereich_text = []\n", "'bereich_text': Text erwartet"),
            ("bereich_offen = \"ja\"\n", "'bereich_offen': true oder false erwartet"),
            ("scan_hinweis = 2\n", "'scan_hinweis': Text erwartet"),
            ("bereich = \"V1\"\nbereich_offen = true\n", "'bereich_offen': true verträgt sich nicht"),
            ("bereich_text = \"x\"\nbereich_offen = true\n", "'bereich_offen': true verträgt sich nicht"),
        ]
        for extra, message in cases:
            with self.subTest(extra=extra):
                text = GOOD.replace('handlungsbedarf = ""\n', 'handlungsbedarf = ""\n' + extra)
                with self.assertRaises(SidecarError) as cm:
                    self.write_read(text)
                self.assertIn("s.md", str(cm.exception))
                self.assertIn(message, str(cm.exception))

    def test_scan_provenance_is_strict(self):
        cases = [
            ('art = "scan"\npfad = "a.pdf"\n', "'herkunft[1].seiten': fehlt"),
            ('art = "scan"\npfad = "a.pdf"\nseiten = "3-"\n', "'herkunft[1].seiten'"),
            ('art = "scan"\npfad = "a.pdf"\nseiten = 3\n', "'herkunft[1].seiten': Text erwartet"),
            ('art = "scan"\nseiten = "3"\n', "'herkunft[1].pfad': fehlt"),
            ('art = "datei"\npfad = "a.pdf"\nseiten = "3"\n', "'herkunft[1].seiten': bei art 'datei' nicht erlaubt"),
            ('art = "scan"\npfad = "a.pdf"\nseiten = "1"\nanhang = "x"\n', "'herkunft[1].anhang': bei art 'scan'"),
        ]
        for table, message in cases:
            with self.subTest(table=table):
                text = GOOD.replace("\n[transkription]", f"\n[[herkunft]]\n{table}\n[transkription]")
                with self.assertRaises(SidecarError) as cm:
                    self.write_read(text)
                self.assertIn(message, str(cm.exception))

    def test_header_refuses_open_with_a_label(self):
        with self.assertRaises(DocumentsError):
            full_header(b"%PDF z").replace(bereich="V1", bereich_offen=True)
        self.assertIsInstance(DocumentHeader, type)


class ScanProvenanceTest(TempDirTestCase):
    def test_same_place_and_line(self):
        a = Provenance.scan("Scan.pdf", "3-5,7", dt.datetime(2026, 12, 1, 10, 15))
        self.assertTrue(a.same_place(Provenance.scan("Scan.pdf", "3-5,7")))
        self.assertFalse(a.same_place(Provenance.scan("Scan.pdf", "3-5")))
        self.assertFalse(a.same_place(Provenance.scan("Andere.pdf", "3-5,7")))
        self.assertEqual(a.line(), "Scan Scan.pdf, Seiten 3-5,7 (gescannt 01.12.2026 10:15)")
        self.assertEqual(Provenance.scan("Scan.pdf", "2").line(), "Scan Scan.pdf, Seite 2")
        self.assertEqual(a.to_dict(), {"art": "scan", "pfad": "Scan.pdf", "seiten": "3-5,7",
                                       "geaendert": "2026-12-01T10:15:00"})

    def test_columns_round_trip(self):
        a = Provenance.scan("Scan.pdf", "3-5,7", dt.datetime(2026, 12, 1, 10, 15))
        row = dict(zip(Provenance.COLUMNS, a.columns()))
        self.assertEqual(row["attachment"], "3-5,7")
        self.assertEqual(Provenance.of_columns(row), a)

    def test_bad_pages_and_pages_on_other_kinds(self):
        for pages in ("", "0", "3-", "a", "1,,2", " 3"):
            with self.subTest(pages=pages), self.assertRaises(DocumentsError):
                Provenance.scan("Scan.pdf", pages)
        with self.assertRaises(DocumentsError):
            Provenance(Provenance.FILE, pfad="x.pdf", seiten="1")
