"""LocalAnalysis: one LocalFindings per page of a synthetic feed (profile fallback; OCR where available)."""
import unittest

from PIL import Image

from papierkram.documents.scan.local.local_analysis import LocalAnalysis
from papierkram.documents.scan.local.local_findings import LocalFindings
from papierkram.documents.scan.local.local_scan_error import LocalScanError
from papierkram.documents.scan.local.ocr_orientation import OcrOrientation

from .local_scan_case import LocalScanCase

EXPECTED_KINDS = {"text_0": "inhalt", "text_180": "inhalt", "text_90": "inhalt", "text_270": "inhalt",
                  "blank": "leer_sicher", "blank_holes_show_through": "leer_sicher", "note": "leer_unsicher",
                  "faint": "inhalt", "privacy": "sichtschutz", "separator_blue": "trenner",
                  "separator_back": "trenner", "separator_green": "trenner"}
ROTATIONS = {"text_0": 0, "text_180": 180, "text_90": 90, "text_270": 270}


class LocalAnalysisTest(LocalScanCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.findings = dict(zip(cls.PAGES, LocalAnalysis(use_ocr=False).analyse(cls.pdf)))

    def test_kinds_per_page(self):
        self.assertEqual({k: f.kind for k, f in self.findings.items()}, EXPECTED_KINDS)

    def test_separator_findings(self):
        blue = self.findings["separator_blue"]
        self.assertTrue(blue.written)
        self.assertFalse(self.findings["separator_back"].written)
        self.assertEqual((blue.rotation, blue.rotation_source, blue.rotation_sure), (270, "format", True))

    def test_profile_rotation_is_only_a_proposal(self):
        for name, expected in ROTATIONS.items():
            f = self.findings[name]
            self.assertEqual((f.rotation, f.rotation_source, f.rotation_sure), (expected, "profil", False), name)
        blank = self.findings["blank"]
        self.assertEqual((blank.rotation, blank.rotation_source), (None, ""))

    def test_findings_are_complete_and_serialisable(self):
        for name, f in self.findings.items():
            self.assertEqual(LocalFindings.from_dict(f.to_dict()), f, name)
            self.assertEqual(len(f.dhash), 64)
            self.assertGreater(f.pixels[0], 0)
            self.assertEqual(f.detector, LocalAnalysis.DETECTOR_VERSION)

    def test_analyse_many_in_processes(self):
        second = self.scan.pdf(self.tmp / "Scan2026-01-01_120100.pdf", [self.scan.blank_page(), self.scan.separator()])
        result = LocalAnalysis.analyse_many([self.pdf, second], workers=2, use_ocr=False)
        self.assertEqual([f.kind for f in result[second]], ["leer_sicher", "trenner"])
        self.assertEqual([f.kind for f in result[self.pdf]], list(EXPECTED_KINDS.values()))

    def test_ocr_required_but_missing(self):
        if OcrOrientation.available():
            self.skipTest("Windows-OCR ist hier verfügbar")
        with self.assertRaises(LocalScanError):
            LocalAnalysis(use_ocr=True)


@unittest.skipUnless(OcrOrientation.available(), "Windows-OCR (winrt-*) nicht installiert")
class OcrOrientationTest(LocalScanCase):
    def test_ocr_decides_all_four_rotations(self):
        findings = dict(zip(self.PAGES, LocalAnalysis(use_ocr=True).analyse(self.pdf)))
        for name, expected in ROTATIONS.items():
            f = findings[name]
            self.assertEqual((f.rotation, f.rotation_source, f.rotation_sure), (expected, "ocr", True), name)
            self.assertIn(f"ocr_{expected}", f.features)

    def test_blank_image_is_undecided(self):
        ocr = OcrOrientation()
        self.assertIsNone(ocr.rotation(ocr.measure(Image.new("L", (1240, 1754), 250))))
