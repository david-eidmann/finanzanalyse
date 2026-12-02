"""PageHasher (content key per page) and PageRenderer (images/JPEG, clockwise rotation, threads)."""
import io
import threading

import pypdfium2 as pdfium
from PIL import Image

from papierkram.documents.scan.local.local_scan_error import LocalScanError
from papierkram.documents.scan.local.page_hasher import PageHasher
from papierkram.documents.scan.local.page_renderer import PageRenderer

from .local_scan_case import LocalScanCase


class PageHasherTest(LocalScanCase):
    def test_one_stable_distinct_hex_key_per_page(self):
        first = PageHasher().hashes(self.pdf)
        self.assertEqual(len(first), len(self.PAGES))
        self.assertEqual(first, PageHasher().hashes(self.pdf))
        self.assertEqual(len(set(first)), len(first))
        self.assertTrue(all(len(h) == 64 and int(h, 16) >= 0 for h in first))

    def test_same_page_in_another_feed_has_the_same_key(self):
        page = self.scan.text_page()
        a = self.scan.pdf(self.tmp / "a.pdf", [page, self.scan.blank_page()])
        b = self.scan.pdf(self.tmp / "b.pdf", [self.scan.faint_page(), page])
        self.assertEqual(PageHasher().hashes(a)[0], PageHasher().hashes(b)[1])

    def test_page_without_image_falls_back_to_rendered_pixels(self):
        doc = pdfium.PdfDocument.new()
        doc.new_page(595, 842)
        path = self.tmp / "leer.pdf"
        doc.save(path)
        doc.close()
        key = PageHasher().hashes(path)
        self.assertEqual(len(key[0]), 64)
        self.assertNotIn(key[0], PageHasher().hashes(self.pdf))


class PageRendererTest(LocalScanCase):
    def test_jpeg_long_edge_and_clockwise_rotation(self):
        with PageRenderer() as renderer:
            upright = Image.open(io.BytesIO(renderer.jpeg(self.pdf, 1, 1000)))
            turned = Image.open(io.BytesIO(renderer.jpeg(self.pdf, 1, 1000, rotation=90, quality=80)))
        self.assertEqual(max(upright.size), 1000)
        self.assertGreater(upright.height, upright.width)
        self.assertEqual(turned.size, (upright.height, upright.width))

    def test_band_is_a_part_of_the_turned_page(self):
        with PageRenderer() as renderer:
            whole = Image.open(io.BytesIO(renderer.jpeg(self.pdf, 1, 1000, rotation=90)))
            band = Image.open(io.BytesIO(renderer.jpeg_band(self.pdf, 1, 1000, 90, 0.45, 1.0)))
        self.assertEqual(band.width, whole.width)
        self.assertAlmostEqual(band.height, whole.height * 0.55, delta=2)

    def test_rotation_turns_a_separator_upright(self):
        with PageRenderer() as renderer:
            slip = Image.open(io.BytesIO(renderer.jpeg(self.pdf, self.page_no("separator_blue"), 800, rotation=270)))
        self.assertGreater(slip.width, slip.height, "the written slip reads across its long side")

    def test_image_at_dpi(self):
        with PageRenderer() as renderer:
            image = renderer.image(self.pdf, 1, 72)
            gray = renderer.image(self.pdf, 1, 72, grayscale=True)
        self.assertAlmostEqual(image.width, 595, delta=3)
        self.assertEqual(gray.mode, "L")

    def test_bad_page_and_rotation_raise(self):
        with PageRenderer() as renderer:
            with self.assertRaisesRegex(LocalScanError, "Seite 99"):
                renderer.image(self.pdf, 99, 72)
            with self.assertRaises(LocalScanError):
                renderer.jpeg(self.pdf, 1, 500, rotation=45)

    def test_unreadable_pdf_raises_user_error(self):
        bad = self.tmp / "kaputt.pdf"
        bad.write_bytes(b"kein pdf")
        with self.assertRaisesRegex(LocalScanError, "kaputt.pdf"):
            PageRenderer().image(bad, 1, 72)

    def test_worker_threads_with_own_renderers(self):
        results, errors = {}, []

        def work(n):
            try:
                with PageRenderer() as renderer:
                    results[n] = [len(renderer.jpeg(self.pdf, p, 400)) for p in range(1, 5)]
            except Exception as exc:  # collected and asserted below
                errors.append(exc)

        threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len({tuple(v) for v in results.values()}), 1, "same bytes from every thread")
