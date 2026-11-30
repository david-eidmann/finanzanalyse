import re
import unittest
from html.parser import HTMLParser

from analysis.report_fixture import ReportFixture
from papierkram.analysis.html_report import HtmlReport

_VOID = {"meta", "br", "hr", "img", "input", "link"}


class _TagChecker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1] == tag, f"unbalanced </{tag}>, open: {self.stack[-3:]}"
        self.stack.pop()


class HtmlReportTest(unittest.TestCase):
    def setUp(self):
        self.html = HtmlReport().render(ReportFixture.full())

    def test_headings_and_titles(self):
        for heading in ("Auffälligkeiten", "Wiederkehrende Zahlungen", "Versicherungen", "Finanzlage",
                        "Datenabdeckung"):
            self.assertIn(f"<h2>{heading}</h2>", self.html)
            self.assertIn(f'href="#', self.html)
        for f in ReportFixture.full()["findings"]:
            self.assertIn(f["title"], self.html)
        self.assertIn('lang="de"', self.html)
        self.assertIn("Stand 27.11.2026", self.html)

    def test_well_formed(self):
        checker = _TagChecker()
        checker.feed(self.html)
        self.assertEqual([], checker.stack)

    def test_standalone(self):
        for forbidden in ("http://", "https://", "<script src", "<link", "<script", "<img"):
            self.assertNotIn(forbidden, self.html)

    def test_german_formats(self):
        for expected in ("1.234,56 €", "119,88 €", "02.11.2026", "01/2025", "7,99 € → 9,99 € (+25,0 %, 11,8 % p. a.)",
                         "ca. 99,00 €", "über PayPal", "wahrscheinlich (55 %)", "sicher (80 %)",
                         "unsicher (30 %)", "… und 6 weitere", "80 von 2497 Buchungen unklar (3,0 %)"):
            self.assertIn(expected, self.html)
        self.assertNotIn("2026-11-02", self.html)

    def test_decided_findings_last_and_muted(self):
        self.assertLess(self.html.index("Mehrfach gleicher Betrag"),
                        self.html.index("Entschiedenes Streaming-Abo"))
        self.assertIn("Entscheidung: gewollt", self.html)
        self.assertIn('class="card decided"', self.html)

    def test_findings_hint_names_the_real_command(self):
        self.assertIn("papierkram findings preis:7", self.html)
        self.assertNotIn("papierkram findings show", self.html)

    def test_total_row_skips_ended(self):
        # 35880 + 11988 + 118800 (ended 5000 excluded) = 166668
        self.assertIn("1.666,68 €", self.html)

    def test_escaping(self):
        data = ReportFixture.full()
        payload = "<script>alert(1)</script>"
        data["findings"][1]["counterparty"] = payload
        data["findings"][1]["evidence"][0]["counterparty"] = payload
        data["recurring"][0]["counterparty"] = payload
        data["insurance"]["contracts"][0]["name"] = payload
        data["coverage"]["accounts"][0]["label"] = payload
        data["position"]["figures"][0]["value_text"] = payload
        data["title"] = payload
        out = HtmlReport().render(data)
        self.assertNotIn("<script", out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)

    def test_missing_key_raises(self):
        data = ReportFixture.full()
        del data["coverage"]
        with self.assertRaises(KeyError):
            HtmlReport().render(data)

    def test_empty_report(self):
        out = HtmlReport().render(ReportFixture.empty())
        self.assertGreaterEqual(len(re.findall("keine Einträge", out)), 8)
        for heading in ("Auffälligkeiten", "Datenabdeckung"):
            self.assertIn(heading, out)
        checker = _TagChecker()
        checker.feed(out)
        self.assertEqual([], checker.stack)


if __name__ == "__main__":
    unittest.main()
