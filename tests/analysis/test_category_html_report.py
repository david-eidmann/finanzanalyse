import datetime as dt
import re
import unittest

from analysis.category_report_case import CategoryReportCase
from analysis.test_html_report import _TagChecker
from finanzanalyse.analysis.category_html_report import CategoryHtmlReport
from finanzanalyse.analysis.category_report_builder import CategoryReportBuilder


class CategoryHtmlReportTest(unittest.TestCase):
    def setUp(self):
        self.data = CategoryReportBuilder(CategoryReportCase.run(), CategoryReportCase.choice(),
                                          dt.datetime(2026, 11, 1, 12, 0)).build()
        self.html = CategoryHtmlReport().render(self.data)

    def test_well_formed_and_self_contained(self):
        checker = _TagChecker()
        checker.feed(self.html)
        self.assertEqual(checker.stack, [])
        self.assertNotRegex(self.html, r"(?i)<link|src=|https?://|@import")
        self.assertIn('lang="de"', self.html)
        self.assertIn("prefers-color-scheme:dark", self.html)
        self.assertIn("@media print", self.html)

    def test_sections(self):
        for heading in ("Pro Monat", "Pro Jahr", "Letzte 12 Monate", "Gegenparteien", "Größte Buchungen",
                        "Nicht enthalten"):
            self.assertIn(f"<h2>{heading}</h2>", self.html)

    def test_chart_has_one_column_per_month(self):
        self.assertEqual(len(re.findall(r'<rect class="hit"', self.html)), len(self.data["months"]))
        self.assertIn('data-m="08/2024" data-t="0,00 €"', self.html)
        self.assertEqual(self.html.count('<g class="inc">'), 2)

    def test_german_amounts_and_texts(self):
        self.assertIn("450,00 €", self.html)
        self.assertIn("Erstattungen und Gutschriften", self.html)
        self.assertIn("02/2026", self.html)
        self.assertIn("nicht vollständig", self.html)
