"""Base case: one synthetic scanner feed per test class (invented pages only), in a temporary directory."""
import tempfile
import unittest
from pathlib import Path

from ..synthetic_scan import GREEN_SLIP, SyntheticScan


class LocalScanCase(unittest.TestCase):
    """self.pdf holds the pages of PAGES in this order (page_no(name) gives the 1-based number)."""

    PAGES = ("text_0", "text_180", "text_90", "text_270", "blank", "blank_holes_show_through", "note", "faint",
             "privacy", "separator_blue", "separator_back", "separator_green")

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        scan = SyntheticScan(dpi=150)
        builders = {
            "text_0": lambda: scan.text_page(0), "text_180": lambda: scan.text_page(180),
            "text_90": lambda: scan.text_page(90), "text_270": lambda: scan.text_page(270),
            "blank": scan.blank_page, "blank_holes_show_through": lambda: scan.blank_page(True, True),
            "note": scan.note_page, "faint": scan.faint_page, "privacy": scan.privacy_page,
            "separator_blue": scan.separator, "separator_back": lambda: scan.separator(written=False),
            "separator_green": lambda: scan.separator("B1", colour=GREEN_SLIP),
        }
        cls.pdf = scan.pdf(cls.tmp / "Scan2026-01-01_120000.pdf", [builders[name]() for name in cls.PAGES])
        cls.scan = scan

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def page_no(self, name: str) -> int:
        return self.PAGES.index(name) + 1
