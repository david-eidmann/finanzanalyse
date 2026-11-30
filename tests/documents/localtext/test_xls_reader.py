"""The old Excel reader against workbooks written by the test's own BIFF8 writer (invented data):
complete text, the shared-string CONTINUE trap, RK/MULRK, cached formula text, dates, and the
refusals (password, Excel 5, FAT cycle, truncated, not OLE)."""
import tempfile
import unittest
from pathlib import Path

from finanzanalyse.documents.localtext.local_text_readers import LocalTextReaders
from finanzanalyse.documents.transcription.errors import (
    PasswordProtectedDocumentError, UnreadableDocumentError)

from .ole_file_builder import OleFileBuilder
from .xls_workbook_builder import XlsWorkbookBuilder


class XlsReaderTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)

    def _write(self, streams: dict[str, bytes], cycle: str | None = None) -> Path:
        path = Path(self._dir.name) / "rechnung.xls"
        path.write_bytes(OleFileBuilder.build(streams, cycle))
        return path

    @staticmethod
    def _invoice(builder: XlsWorkbookBuilder) -> None:
        cells = builder.add_sheet("Rechnung")
        cells += [builder.label_sst(0, 0, "Rechnung 4711"), builder.label_sst(0, 2, "Musterfirma GmbH")]
        cells += [builder.label_sst(1, 0, "Position"), builder.label_sst(1, 1, "Menge"),
                  builder.label_sst(1, 2, "Betrag")]
        cells += [builder.label_sst(2, 0, "Schraube Größe M4", runs=2, phonetic=5), builder.rk(2, 1, (7 << 2) | 2),
                  builder.rk(2, 2, (12345 << 2) | 3)]
        cells += [builder.label_sst(3, 0, "Mutter"), builder.mulrk(3, 1, [(0, (3 << 2) | 2), (0, (-50 << 2 & 0xFFFFFFFF) | 3)])]
        cells += [builder.label_sst(5, 0, "Datum"), builder.number(5, 1, 46000.0, XlsWorkbookBuilder.DATE),
                  builder.number(5, 2, 46000.5, XlsWorkbookBuilder.CUSTOM_DATE)]
        cells += builder.formula_text(6, 0, "Summe ü")
        cells += [builder.number(6, 2, 123.45), builder.boolean(6, 1, True)]
        cells += [builder.label_sst(7, 0, "Preis in " + "x" * 40 + " € netto")]
        for index in range(320):
            cells.append(builder.label_sst(8 + index, 0, f"Zeile {index:03d} Musterstraße"))
        hidden = builder.add_sheet("Notizen", hidden=True)
        hidden.append(builder.label_sst(5, 2, "nur intern"))
        builder.add_sheet("Diagramm1", kind=2)
        builder.add_sheet("Leer")

    def test_text_complete_and_correct(self):
        builder = XlsWorkbookBuilder(max_record=97)
        self._invoice(builder)
        extracted = LocalTextReaders.read(self._write({"Workbook": builder.build()}))
        text = extracted.text
        self.assertTrue(text.startswith("<!-- Blatt 1: Rechnung -->\n\n| Rechnung 4711 |  | Musterfirma GmbH |\n"
                                        "| --- | --- | --- |\n| Position | Menge | Betrag |\n"
                                        "| Schraube Größe M4 | 7 | 123.45 |\n| Mutter | 3 | -0.5 |\n"
                                        "| Datum | 2025-12-09 | 2025-12-09 12:00 |\n| Summe ü | WAHR | 123.45 |\n"
                                        "| Preis in " + "x" * 40 + " € netto |  |  |\n"), text[:600])
        for index in range(320):
            self.assertIn(f"| Zeile {index:03d} Musterstraße |  |  |\n", text)
        self.assertTrue(text.endswith("<!-- Blatt 2: Notizen (ausgeblendet) -->\n\nnur intern\n\n"
                                      "<!-- Blatt 3: Leer -->\n\n[leeres Blatt]\n"), text[-200:])
        self.assertEqual(extracted.parts, 3)
        self.assertEqual(extracted.table_heads[0][2], ("Schraube Größe M4", "7", "123.45"))
        self.assertEqual(len(extracted.table_heads[0]), 40)
        self.assertEqual(extracted.table_heads[1], (("nur intern",),))
        self.assertEqual(len(extracted.table_heads), 2)
        self.assertEqual(len(extracted.notes), 1)
        self.assertIn("Diagramm1", extracted.notes[0])

    def test_password_is_refused(self):
        builder = XlsWorkbookBuilder(password=True)
        builder.add_sheet("A").append(builder.label_sst(0, 0, "geheim"))
        with self.assertRaises(PasswordProtectedDocumentError):
            LocalTextReaders.read(self._write({"Workbook": builder.build()}))

    def test_excel5_and_broken_files_are_refused_with_the_way_in(self):
        builder = XlsWorkbookBuilder()
        self._invoice(builder)
        stream = builder.build()
        self.assertGreater(len(stream), 4096)
        cases = {
            "excel5": self._write({"Book": b"\x09\x08\x08\x00\x00\x05\x05\x00" + bytes(64)}),
        }
        cases["cycle"] = self._write({"Workbook": stream}, cycle="Workbook")
        whole = OleFileBuilder.build({"Workbook": stream})
        truncated = Path(self._dir.name) / "kurz.xls"
        truncated.write_bytes(whole[:len(whole) // 2])
        cases["truncated"] = truncated
        cases["not ole"] = Path(self._dir.name) / "text.xls"
        cases["not ole"].write_text("Rechnung 4711;123,45\n", encoding="utf-8")
        for case, path in cases.items():
            with self.subTest(case), self.assertRaises(UnreadableDocumentError) as caught:
                LocalTextReaders.read(path)
            self.assertNotIsInstance(caught.exception, PasswordProtectedDocumentError)
            self.assertIn("in Excel als .xlsx speichern", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
