"""The review page: every page place exactly once whatever the plan says, escaping, the check sum, the
thumbnail cache, 'scan stand' and the stage write it. Invented pages only."""
from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace

from documents.scan.review.review_case import ReviewCase
from papierkram.documents.scan.ai.page_prompt import PagePrompt
from papierkram.documents.scan.ai.page_reading import PageReading
from papierkram.documents.scan.ai.verify_prompt import VerifyPrompt
from papierkram.documents.scan.grouping.page_disposition import PageDisposition
from papierkram.documents.scan.grouping.plan_document import PlanDocument
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.review.review_page import ReviewPage
from papierkram.documents.scan.review.review_stage import ReviewStage


class ReviewPageTest(ReviewCase):
    def write(self, plan=None):
        return ReviewPage(self.store()).write(plan)

    def assert_every_page_once(self, html: str):
        self.assertEqual(Counter(self.REFS), Counter(self.refs_shown(html)))

    def test_every_page_exactly_once_for_several_plans(self):
        plans = {
            "leer": [],
            "alle": [["1.1", "1.2"], ["1.3"], ["2.2"]],
            "vergessen": [["1.1", "1.2"]],                      # 1.3 and 2.2: content in no document
            "umgestellt": [["2.2", "1.1"], ["1.3", "1.2"]],
            "leere_seite_im_dokument": [["1.1", "1.4", "1.2"], ["1.3", "2.2"]],
        }
        for name, documents in plans.items():
            with self.subTest(plan=name):
                self.plan(*documents)
                result = self.write()
                html = self.page_html()
                self.assert_every_page_once(html)
                self.assertEqual(len(self.REFS), result.pages)
                self.assertIn("Seiten gescannt =", html)

    def test_forgotten_content_page_is_unclear_with_a_command(self):
        self.plan(["1.1", "1.2"])
        self.write()
        html = self.page_html()
        attention = html[html.index('id="achtung"'):html.index('id="dokumente"')]
        self.assertIn('data-ref="1.3"', attention)
        self.assertIn('data-ref="2.2"', attention)
        self.assertIn("papierkram scan seite 1.3 --nach D1", attention)
        self.assertIn("in keinem Dokument", attention)

    def test_unknown_page_in_plan_is_a_warning(self):
        plan = ScanPlan()
        plan.put_document(PlanDocument(nr=plan.new_nr(), pages=("ab" * 32, self.hash["1.1"])))
        plan.save(self.store().paths.plan_file)
        self.write()
        html = self.page_html()
        self.assertIn("Achtung, Gunnar", html)
        self.assertIn("in keinem Scan vorkommt", html)
        self.assert_every_page_once(html)

    def test_check_sum_and_sorted_out(self):
        self.plan(["1.1", "1.2"], ["1.3", "2.2"])
        self.write()
        html = self.page_html()
        self.assertIn("9 Seiten gescannt = 4 in Dokumenten + 1 leer + 1 Sichtschutz + 2 Trenner + 1 Dubletten "
                      "+ 0 unklar", html)
        self.assertIn("jede Seite genau einmal", html)
        out = html[html.index('id="aussortiert"'):html.index('id="befehle"')]
        for ref in ("1.4", "2.1", "2.3"):
            self.assertIn(f'data-ref="{ref}"', out)
        self.assertIn("Dublette von 1.1", out)
        self.assertIn("papierkram scan seite 1.4 --inhalt", out)
        self.assertIn('href="roh/Scan2026-12-01_100000.pdf#page=4"', out)
        self.assertNotIn("<script src", html)
        self.assertNotIn("http", html.replace("http-equiv", ""))

    def test_titles_and_readings_are_escaped(self):
        plan = ScanPlan()
        plan.put_document(PlanDocument(nr=plan.new_nr(), pages=(self.hash["1.1"],),
                                       title="<script>alert(1)</script>", sender='A & "B"', note="<b>x</b>"))
        plan.put_disposition(PageDisposition(page=self.hash["1.2"], kind="unklar", reason="<img src=x>"))
        plan.save(self.store().paths.plan_file)
        self.write()
        html = self.page_html()
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("A &amp; &quot;B&quot;", html)
        self.assertNotIn("<img src=x>", html)
        self.assert_every_page_once(html)

    def test_thumbnails_are_cached(self):
        self.plan(["1.1", "1.2"])
        first = self.write()
        second = self.write()
        self.assertGreater(first.rendered, 0)
        self.assertEqual(0, second.rendered)
        self.assertTrue((self.store().paths.root / "vorschau").is_dir())

    def test_scan_stand_writes_the_page(self):
        self.plan(["1.1", "1.2", "1.3"])
        code, out, err = self.cli("scan", "stand")
        self.assertEqual(0, code, out + err)
        self.assertIn("Prüfseite:", out)
        self.assertIn("Seitenbilanz: 9 Seiten gescannt", out)
        self.assertTrue(self.store().paths.review_file.is_file())
        code, out, err = self.cli("scan", "stand", "--json")
        self.assertEqual(0, code, out + err)
        self.assertTrue(json.loads(out)["pruefseite"]["bilanz_ok"])

    def test_stage_writes_the_page_into_the_report(self):
        self.plan(["1.1"])
        said = []
        rc = SimpleNamespace(store=self.store(), settings=SimpleNamespace(separator_side="danach"), say=said.append)
        report = SimpleNamespace(stage_reports={})
        ReviewStage(rc).run(report)
        self.assertIn("pruefseite", report.stage_reports)
        self.assertTrue(said and said[0].startswith("Prüfseite:"))
        self.assert_every_page_once(self.page_html())

    def test_reading_doubt_uses_the_reading_of_record(self):
        store = self.store()
        record = store.page(self.hash["1.2"])
        def reading(role, version, text, page):
            return PageReading(model="m", prompt_version=version, edge=100, sent_rotation=0, usage={}, usd="0",
                               datum="2026-12-01", role=role,
                               answer={"art": "inhalt", "drehung": 0, "transkript": text, "seite": page})
        record = record.with_reading(reading("lesen", PagePrompt.VERSION, "Betrag 123,45", 2))
        record = record.with_reading(reading("klaeren", VerifyPrompt.VERSION, "Betrag 128,45", 9))
        store.save_page(record)
        self.plan(["1.1", "1.2"], ["1.3"], ["2.2"])
        self.write()
        html = self.page_html()
        attention = html[html.index('id="achtung"'):html.index('id="dokumente"')]
        self.assertIn("Lesung unsicher: 1.2 (Zahlen weichen ab", attention)
        self.assertIn("S. 2", html)                   # printed page no. of the reader reading, not the last one
        self.assertNotIn("S. 9", html)
        self.assert_every_page_once(html)
