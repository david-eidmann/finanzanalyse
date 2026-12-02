"""The local detectors on invented scanner pages: separator, blank, privacy pattern, fingerprint, profile."""
from papierkram.documents.scan.local.blank_detector import BlankDetector
from papierkram.documents.scan.local.page_fingerprint import PageFingerprint
from papierkram.documents.scan.local.page_raster import DPI, PageRaster
from papierkram.documents.scan.local.page_renderer import PageRenderer
from papierkram.documents.scan.local.privacy_pattern_detector import PrivacyPatternDetector
from papierkram.documents.scan.local.profile_orientation import ProfileOrientation
from papierkram.documents.scan.local.separator_detector import SeparatorDetector

from .local_scan_case import LocalScanCase


class DetectorsTest(LocalScanCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with PageRenderer() as renderer:
            cls.rasters = {name: PageRaster(renderer.image(cls.pdf, i + 1, DPI)) for i, name in enumerate(cls.PAGES)}
            cls.sizes = {name: renderer.pdf(cls.pdf).size_pt(i + 1) for i, name in enumerate(cls.PAGES)}

    def blank_class(self, name):
        detector = BlankDetector()
        raster = self.rasters[name]
        return detector.classify(raster, detector.measure(raster))

    def test_separator_by_format_and_colour(self):
        detector = SeparatorDetector()
        for name in self.PAGES:
            self.assertEqual(detector.is_separator(*self.sizes[name]), name.startswith("separator"), name)
        for name in ("separator_blue", "separator_back", "separator_green"):
            self.assertTrue(detector.colour_confirms(self.rasters[name]), name)
        self.assertFalse(detector.colour_confirms(self.rasters["text_0"]))
        self.assertTrue(detector.is_separator(572.4, 261.4), "a slip lying sideways is still a slip")

    def test_separator_written_side(self):
        detector = SeparatorDetector()
        self.assertTrue(detector.written(self.rasters["separator_blue"]))
        self.assertTrue(detector.written(self.rasters["separator_green"]))
        self.assertFalse(detector.written(self.rasters["separator_back"]))

    def test_white_pages_are_blank_for_sure(self):
        self.assertEqual(self.blank_class("blank"), "leer_sicher")
        self.assertEqual(self.blank_class("blank_holes_show_through"), "leer_sicher")
        self.assertEqual(BlankDetector().measure(self.rasters["blank_holes_show_through"])["n_holes"], 2)

    def test_content_is_never_blank_for_sure(self):
        for name in ("note", "faint", "text_0", "text_90", "privacy"):
            self.assertNotEqual(self.blank_class(name), "leer_sicher", name)
        self.assertIsNone(self.blank_class("text_0"))

    def test_privacy_pattern(self):
        detector = PrivacyPatternDetector()
        self.assertTrue(detector.is_privacy_pattern(self.rasters["privacy"]))
        for name in ("text_0", "text_90", "blank", "faint", "note"):
            self.assertFalse(detector.is_privacy_pattern(self.rasters[name]), name)

    def test_fingerprint(self):
        fp = PageFingerprint()
        a = fp.dhash(self.rasters["text_0"].gray)
        self.assertEqual(len(a), 64)
        self.assertEqual(fp.distance(a, fp.dhash(self.rasters["text_0"].gray)), 0)
        self.assertGreater(fp.distance(a, fp.dhash(self.rasters["privacy"].gray)), 40)

    def test_profile_orientation_proposal(self):
        profile = ProfileOrientation()
        for name, expected in (("text_0", 0), ("text_180", 180), ("text_90", 90), ("text_270", 270)):
            self.assertEqual(profile.rotation(profile.measure(self.rasters[name])), expected, name)
        self.assertIsNone(profile.rotation(profile.measure(self.rasters["blank"])))
