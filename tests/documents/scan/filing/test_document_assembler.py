"""DocumentAssembler on invented pages: reading order, /Rotate per page, exact page count, upright rendering,
the original image streams (no re-encoding) and the same bytes for the same document."""
from pathlib import Path

import pypdfium2 as pdfium
from PIL import ImageStat

from documents.scan.synthetic_scan import SyntheticScan
from papierkram.documents.scan.feed_record import FeedRecord
from papierkram.documents.scan.filing.assembly_page import AssemblyPage
from papierkram.documents.scan.filing.document_assembler import DocumentAssembler
from papierkram.documents.scan.local.scan_pdf import ScanPdf
from papierkram.documents.scan.scan_error import ScanError
from support.scratch_dirs import TempDirTestCase


class _Store:
    def __init__(self, folder: Path):
        self.folder = folder

    def raw_path(self, feed):
        return self.folder / feed.file


class DocumentAssemblerTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.scan = SyntheticScan(dpi=40, noise=False)
        pages = [self.scan.text_page(lines=3), self.scan.text_page(rotation=180, lines=6), self.scan.blank_page()]
        self.scan.pdf(self.tmp / "Scan2026-01-05_101500.pdf", pages)
        self.feed = FeedRecord(nr=1, sha256="a" * 64, name="Scan2026-01-05_101500.pdf",
                               file="Scan2026-01-05_101500.pdf", scanned="2026-01-05T10:15:00",
                               modified="2026-01-05T10:15:00", taken="2026-01-05", blocked="",
                               pages=("h1", "h2", "h3"))
        self.assembler = DocumentAssembler(_Store(self.tmp))

    def pages(self):
        return [AssemblyPage(self.feed, 2, 180, "h2"), AssemblyPage(self.feed, 1, 0, "h1")]

    def test_order_rotation_count_and_streams(self):
        out = self.assembler.assemble(self.pages(), self.tmp / "ablage" / "D1.pdf")
        pdf = pdfium.PdfDocument(out)
        try:
            self.assertEqual(2, len(pdf))
            self.assertEqual([180, 0], [pdf[i].get_rotation() for i in range(2)])
        finally:
            pdf.close()
        with ScanPdf(out) as assembled, ScanPdf(self.tmp / self.feed.file) as raw:
            self.assertEqual(raw.raw_images(2), assembled.raw_images(1), "original JPEG stream, not re-encoded")
            self.assertEqual(raw.raw_images(1), assembled.raw_images(2))

    def test_renders_upright(self):
        out = self.assembler.assemble(self.pages(), self.tmp / "D1.pdf")
        pdf = pdfium.PdfDocument(out)
        try:
            image = pdf[0].render(scale=0.5).to_pil().convert("L")
        finally:
            pdf.close()
        w, h = image.size
        top = ImageStat.Stat(image.crop((0, 0, w, h // 2))).mean[0]
        bottom = ImageStat.Stat(image.crop((0, h // 2, w, h))).mean[0]
        self.assertLess(top, bottom, "the text block of the turned page is at the top once rotated")

    def test_same_document_same_bytes(self):
        a = self.assembler.assemble(self.pages(), self.tmp / "a.pdf").read_bytes()
        b = self.assembler.assemble(self.pages(), self.tmp / "b.pdf").read_bytes()
        self.assertEqual(a, b)
        other = self.assembler.assemble(list(reversed(self.pages())), self.tmp / "c.pdf").read_bytes()
        self.assertNotEqual(a, other)

    def test_missing_page_is_an_error(self):
        with self.assertRaises(ScanError):
            self.assembler.assemble([AssemblyPage(self.feed, 9, 0, "x")], self.tmp / "x.pdf")
        with self.assertRaises(ScanError):
            self.assembler.assemble([], self.tmp / "y.pdf")
