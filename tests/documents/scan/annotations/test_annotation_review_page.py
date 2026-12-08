"""The marking on the review page: stable keys on every page and document (they survive a rewrite after a fix),
the marks read so far embedded and shown, values escaped, the marking adds little to the page, and the script
keeps to its promises (delegated events, storage in try/catch, filters, counter, download only)."""
from __future__ import annotations

import json
import re

from documents.scan.annotations.annotation_case import AnnotationCase
from papierkram.documents.scan.review.marking_assets import MarkingAssets
from papierkram.documents.scan.review.review_page import ReviewPage


class AnnotationReviewPageTest(AnnotationCase):
    def keys(self, html: str) -> dict[str, str]:
        return dict(re.findall(r'data-ref="([^"]+)" data-h="([0-9a-f]{64})"', html))

    def marking_data(self, html: str) -> dict:
        blob = re.search(r'<script type="application/json" id="anm-daten">(.*?)</script>', html, re.S).group(1)
        return json.loads(blob)

    def test_stable_keys_survive_a_rewrite(self):
        ReviewPage(self.store()).write()
        html = self.page_html()
        first = self.keys(html)
        self.assertEqual(sorted(self.REFS), sorted(first))
        self.assertEqual({r: self.hash[r] for r in self.REFS}, first)
        self.assertIn(f'id="D1" data-k="{self.hash["1.1"]}"', html)
        code, out, err = self.cli("scan", "trennen", "D1", "1.2")
        self.assertEqual(0, code, out + err)
        html = self.page_html()
        self.assertEqual(first, self.keys(html))
        self.assertIn(f'id="D3" data-k="{self.hash["1.2"]}"', html)
        self.assertEqual(self.stack, self.marking_data(html)["stapel"])

    def test_marks_read_are_shown_and_known_to_the_script(self):
        self.ok("einlesen", str(self.fixture()))
        html = self.page_html()
        data = self.marking_data(html)
        self.assertEqual((5, 5), (data["eingelesen"], data["offen"]))
        self.assertIn(f"p:{self.hash['1.4']}|1.4|drehen|180|", data["bekannt"])
        self.assertIn(f"d:{self.hash['1.1']}||anmerkung||Titel stimmt nicht", data["bekannt"])
        self.assertEqual(["leer", "inhalt", "neu", "zum_vorigen", "dublette", "drehen", "nochmal_lesen", "ok"],
                         [m["name"] for m in data["marken"]])
        figure = re.search(r'<figure class="([^"]*)" id="p-1\.4".*?</figure>', html, re.S)
        self.assertIn("an-mk", figure.group(1))
        self.assertIn("<b>A2</b> drehen 180°", figure.group(0))
        self.assertIn("Anmerkung: „Rückseite mit Stempel“", figure.group(0))
        article = re.search(r'<article class="([^"]*)" id="D1".*?</h4>.*?</p>(.*?)<div class="pages">', html, re.S)
        self.assertIn("an-mk", article.group(1))
        self.assertIn("Titel stimmt nicht", article.group(2))
        self.assertIn("Trennblatt V2 „Vogler Ordner“", html)
        self.assertEqual(sorted(self.REFS), sorted(self.refs_shown(html)))     # still every page exactly once

    def test_text_is_escaped(self):
        self.ok("einlesen", str(self.export([self.page("1.2", anmerkung="</script><b>fett</b> & \"x\"")])))
        html = self.page_html()
        self.assertIn("&lt;/script&gt;&lt;b&gt;fett&lt;/b&gt; &amp; &quot;x&quot;", html)
        blob = re.search(r'id="anm-daten">(.*?)</script>', html, re.S).group(1)
        self.assertNotIn("<", blob)
        self.assertIn("\\u003c/script>", blob)
        self.assertIn('</script><b>fett</b> & "x"', "".join(self.marking_data(html)["bekannt"]))

    def test_marking_adds_little_to_the_page(self):
        ReviewPage(self.store()).write()
        html = self.page_html()
        pages = len(self.REFS)
        attributes = sum(len(m) for m in re.findall(r' data-[hk]="[0-9a-f]*"', html))
        blob = len(re.search(r'id="anm-daten">(.*?)</script>', html, re.S).group(1))
        assets = len(MarkingAssets.CSS.encode()) + len(MarkingAssets.SCRIPT.encode())
        self.assertLessEqual(attributes, 80 * (pages + html.count(" data-k=")))   # one attribute per page and document
        self.assertLess(assets, 24_000)                           # fixed part, whatever the number of pages
        self.assertLess(blob, 2_000)                              # without marks only the buttons
        # 1324 pages: about 24 KB + 1324 * 80 B = 130 KB on a page of about 12 MB (around 1 %)
        self.assertLess(24_000 + 1324 * 80, 0.015 * 12_000_000)

    def test_script_promises(self):
        script = MarkingAssets.SCRIPT
        self.assertIn("document.addEventListener('mouseover', near)", script)       # one delegated listener
        self.assertIn("document.addEventListener('click', function (ev)", script)
        self.assertNotIn("querySelectorAll('figure.pg').forEach", script)          # nothing per page at load
        self.assertIn("try { storage = window.localStorage", script)
        self.assertIn("catch (e) { storage = null; }", script)
        self.assertIn("noch nicht gespeichert", script)
        self.assertIn("nur Markiertes", script)
        self.assertIn("nur Unklares/Strittiges", script)
        self.assertIn("Anmerkungen speichern", script)
        self.assertIn("Sag dem Agenten", script)
        self.assertIn("st-trenner", script)                                         # slip fields only on separators
        self.assertIn("Anmerkung für die KI", script)
        for forbidden in ("fetch(", "XMLHttpRequest", "http://", "https://", "import(", "src="):
            self.assertNotIn(forbidden, script)
        for name in ("f-mk", "f-un"):
            self.assertIn(f"body.{name}", MarkingAssets.CSS)
