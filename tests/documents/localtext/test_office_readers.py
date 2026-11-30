"""docx, xlsx, pptx, OpenDocument: the text is complete and in order (invented content)."""
import time
from datetime import date, timedelta

from finanzanalyse.documents.localtext.docx_reader import DocxReader
from finanzanalyse.documents.localtext.odf_reader import OdfReader
from finanzanalyse.documents.localtext.pptx_reader import PptxReader
from finanzanalyse.documents.localtext.spreadsheet_values import SpreadsheetValues
from finanzanalyse.documents.localtext.xlsx_reader import XlsxReader
from support.scratch_dirs import TempDirTestCase

from .office_package_builder import OfficePackageBuilder as B


def paragraph(text, style=None):
    props = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{props}<w:r><w:t>{text}</w:t></w:r></w:p>"


class DocxReaderTest(TempDirTestCase):
    def test_header_paragraphs_table_in_order(self):
        table = ("<w:tbl><w:tr><w:tc>" + paragraph("Posten") + "</w:tc><w:tc>" + paragraph("Preis") + "</w:tc></w:tr>"
                 "<w:tr><w:tc>" + paragraph("Tee | grün") + "</w:tc><w:tc>" + paragraph("3,50") + "</w:tc></w:tr></w:tbl>")
        deleted = "<w:p><w:del><w:r><w:delText>gelöscht</w:delText></w:r></w:del></w:p>"
        path = B.docx(self.tmp / "brief.docx", paragraph("Titel", "Heading1") + paragraph("Guten Tag") + table
                      + deleted + paragraph("Schluss"),
                      {"word/header1.xml": '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                           f'{paragraph("Erfundene Firma GmbH, Musterweg 1")}</w:hdr>',
                       "word/footnotes.xml": '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                             f'<w:footnote w:id="1">{paragraph("Siehe Anlage")}</w:footnote></w:footnotes>'})
        result = DocxReader().read(path)
        text = result.text
        order = [text.index(s) for s in ("Kopf- und Fußzeilen:", "Erfundene Firma", "# Titel", "Guten Tag", "| Posten | Preis |",
                                         "Tee \\| grün", "Schluss", "Fußnoten:", "Siehe Anlage")]
        self.assertEqual(order, sorted(order))
        self.assertNotIn("gelöscht", text)
        self.assertEqual(result.table_heads, ((("Posten", "Preis"), ("Tee | grün", "3,50")),))


class XlsxReaderTest(TempDirTestCase):
    STYLES = ('<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<numFmts count="1"><numFmt numFmtId="164" formatCode="dd.mm.yyyy\\ hh:mm"/></numFmts>'
              '<cellXfs count="3"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/></cellXfs></styleSheet>')

    def test_two_sheets_shared_strings_dates_numbers(self):
        sheet1 = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
                  '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2" s="1"><v>46000</v></c><c r="C2"><v>12.5</v></c></row>'
                  '<row r="4"><c r="A4"><v>7</v></c><c r="C4" s="2"><v>45000.5</v></c></row>')
        sheet2 = ('<row r="1"><c r="A1" t="inlineStr"><is><t>Summe</t></is></c><c r="B1"><f>1+2</f><v>3</v></c>'
                  '<c r="C1" t="b"><v>1</v></c></row>')
        path = B.xlsx(self.tmp / "t.xlsx", [("Erste", sheet1), ("Zweite", sheet2)],
                      ["Name", "Datum", "Betrag", "Erfunden GmbH"], self.STYLES)
        result = XlsxReader().read(path)
        text = result.text
        d1 = (date(1899, 12, 30) + timedelta(46000)).isoformat()
        d2 = (date(1899, 12, 30) + timedelta(45000)).isoformat() + " 12:00"
        self.assertIn("<!-- Blatt 1: Erste -->", text)
        self.assertIn("<!-- Blatt 2: Zweite -->", text)
        self.assertIn(f"| Erfunden GmbH | {d1} | 12.5 |", text)
        self.assertIn(f"| 7 |  | {d2} |", text)           # B stays empty: columns aligned
        self.assertIn("| Summe | 3 | WAHR |", text)
        self.assertLess(text.index("Erfunden GmbH"), text.index("Summe"))
        self.assertEqual(result.parts, 2)
        self.assertEqual(len(result.table_heads), 2)
        self.assertEqual(result.table_heads[0][0], ("Name", "Datum", "Betrag"))


    def test_excel_escapes_are_decoded(self):
        """_xHHHH_ as Excel reads it: a code unit, '_x005F_' the underscore that keeps a literal escape"""
        sheet = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                 '<row r="2"><c r="A2" t="inlineStr"><is><t>Tab_x0009_Ende</t></is></c><c r="B2" t="s"><v>2</v></c></row>'
                 '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3" t="str"><f>A1</f><v>Kopf_x000D_</v></c></row>')
        path = B.xlsx(self.tmp / "e.xlsx", [("A", sheet)],
                      ["Posten_x000D_\r\n_x000D_\r\nzwei", "Stück_x005F_x000D_", "_x000D_\r\n_x000D_\r\n",
                       "Herz _xD83D__xDC9A_"], self.STYLES)
        text = XlsxReader().read(path).text
        self.assertIn("| Posten zwei | Stück_x000D_ |", text)
        self.assertIn("| Tab Ende |  |", text)                     # B2 holds only line ends: empty
        self.assertIn("| Herz \U0001F49A | Kopf |", text)


class SpreadsheetValuesTest(TempDirTestCase):
    def test_which_format_codes_are_dates(self):
        for code in ("General", "Standard", "@", "", "0.00E+00", "# ?/?", "[Red]0.00", '0.0 "Tage und Monate"',
                     r"\d0", "[h]:mm", "[mm]:ss", "[>100]0;[<0]-0", r"#,##0.00\ [$EUR]", "Standard;[Red]Standard"):
            self.assertFalse(SpreadsheetValues.is_date_code(code), code)
        for code in ("dd.mm.yyyy", "[$-407]d. mmmm yyyy", "hh:mm", "yyyy-mm-dd;@"):
            self.assertTrue(SpreadsheetValues.is_date_code(code), code)


    def test_duration_is_no_date(self):
        values = SpreadsheetValues(False)
        self.assertEqual(values.text("1.5625", False, SpreadsheetValues.duration_kind("[h]:mm")), "37:30")
        self.assertEqual(values.text("0.5", False, SpreadsheetValues.duration_kind("[h]:mm:ss")), "12:00:00")
        self.assertEqual(values.text("12345678901.25", False), "12345678901.25")


class FidelityTest(TempDirTestCase):
    def test_docx_merged_cells_and_nested_table_heads(self):
        def cell(text, span=0):
            props = f'<w:tcPr><w:gridSpan w:val="{span}"/></w:tcPr>' if span else ""
            return f"<w:tc>{props}{paragraph(text)}</w:tc>"
        inner = ("<w:tbl><w:tr>" + cell("Buchungstag") + cell("Betrag") + "</w:tr><w:tr>" + cell("01.03.") + cell("5,00")
                 + "</w:tr></w:tbl>")
        table = ("<w:tbl><w:tr>" + "".join(cell(t) for t in ("Pos", "Artikel", "Menge", "Betrag")) + "</w:tr>"
                 "<w:tr>" + cell("1") + cell("Wartung", 2) + cell("120,00") + "</w:tr></w:tbl>")
        framed = f"<w:tbl><w:tr><w:tc>{inner}<w:p/></w:tc></w:tr></w:tbl>"
        result = DocxReader().read(B.docx(self.tmp / "m.docx", table + framed))
        self.assertIn("| 1 | Wartung |  | 120,00 |", result.text)
        heads = [h[0] for h in result.table_heads]
        self.assertIn(("Buchungstag", "Betrag"), heads)      # the table inside the frame table is reported
        self.assertEqual(len(heads), 3)

    def test_odt_nested_table_head(self):
        inner = ('<table:table><table:table-row><table:table-cell><text:p>Valuta</text:p></table:table-cell>'
                 '<table:table-cell><text:p>Betrag</text:p></table:table-cell></table:table-row></table:table>')
        body = ('<office:text><table:table><table:table-row><table:table-cell>' + inner +
                '</table:table-cell></table:table-row></table:table></office:text>')
        result = OdfReader().read(B.odf(self.tmp / "n.odt", body))
        self.assertIn(("Valuta", "Betrag"), [h[0] for h in result.table_heads])

    def test_xlsx_formula_without_value_is_marked(self):
        sheet = '<row r="1"><c r="A1" t="inlineStr"><is><t>Brutto</t></is></c><c r="B1"><f>B3*1.19</f></c></row>'
        result = XlsxReader().read(B.xlsx(self.tmp / "f.xlsx", [("A", sheet)], [], XlsxReaderTest.STYLES))
        self.assertIn("[Formel ohne gespeicherten Wert]", result.text)
        self.assertTrue(any("1 Formelzelle(n) ohne gespeicherten Wert" in n for n in result.notes))


class PptxReaderTest(TempDirTestCase):
    def test_slides_in_order_with_notes(self):
        def shape(text):
            return f"<p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>"
        path = B.pptx(self.tmp / "p.pptx", [(shape("Quartalszahlen") + shape("Umsatz gestiegen"), "Nur intern"),
                                            (shape("Ausblick"), "")])
        result = PptxReader().read(path)
        text = result.text
        order = [text.index(s) for s in ("<!-- Folie 1 -->", "Quartalszahlen", "Umsatz gestiegen", "Notizen:",
                                         "Nur intern", "<!-- Folie 2 -->", "Ausblick")]
        self.assertEqual(order, sorted(order))
        self.assertEqual(result.parts, 2)


class OdfReaderTest(TempDirTestCase):
    def test_odt_text_table_and_list(self):
        body = ('<office:text><text:h text:outline-level="1">Vertrag</text:h><text:p>Erster<text:s text:c="2"/>Satz</text:p>'
                '<text:list><text:list-item><text:p>Punkt eins</text:p></text:list-item></text:list>'
                '<table:table><table:table-row><table:table-cell><text:p>A</text:p></table:table-cell>'
                '<table:table-cell><text:p>B</text:p></table:table-cell></table:table-row>'
                '<table:table-row><table:table-cell><text:p>1</text:p></table:table-cell>'
                '<table:table-cell><text:p>2</text:p></table:table-cell></table:table-row></table:table></office:text>')
        text = OdfReader().read(B.odf(self.tmp / "a.odt", body)).text
        order = [text.index(s) for s in ("# Vertrag", "Erster  Satz", "- Punkt eins", "| A | B |", "| 1 | 2 |")]
        self.assertEqual(order, sorted(order))

    def test_odt_text_box_paragraphs_keep_their_lines(self):
        box = ('<text:p>Anker<draw:frame><draw:text-box><text:p>Erika Muster</text:p>'
               '<text:p>Musterweg 20</text:p><text:p>12345 Musterstadt</text:p></draw:text-box></draw:frame></text:p>'
               '<text:p>Sehr geehrte Damen und Herren</text:p>')
        text = OdfReader().read(B.odf(self.tmp / "box.odt", f"<office:text>{box}</office:text>")).text
        self.assertEqual(text, "Anker\nErika Muster\nMusterweg 20\n12345 Musterstadt\n\nSehr geehrte Damen und Herren\n")

    def test_ods_repeated_empty_rows_stay_cheap(self):
        empty = ('<table:table-row table:number-rows-repeated="1048000">'
                 '<table:table-cell table:number-columns-repeated="16000"/></table:table-row>')
        body = ('<office:spreadsheet><table:table table:name="Konto">'
                '<table:table-row><table:table-cell table:number-columns-repeated="3"/>'
                '<table:table-cell><text:p>Kopf</text:p></table:table-cell></table:table-row>' + empty +
                '<table:table-row><table:table-cell><text:p>x</text:p></table:table-cell></table:table-row>' + empty +
                '</table:table></office:spreadsheet>')
        path = B.odf(self.tmp / "a.ods", body)
        started = time.monotonic()
        result = OdfReader().read(path)
        self.assertLess(time.monotonic() - started, 3)
        self.assertIn("<!-- Blatt 1: Konto -->", result.text)
        self.assertIn("|  |  |  | Kopf |", result.text)
        self.assertEqual(result.parts, 1)
