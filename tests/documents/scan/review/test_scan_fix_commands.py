"""The fix commands end to end ('scan trennen|verbinden|seite|trenner'): a wrong reference is a clear error and
changes nothing; the happy path saves the plan, rewrites the review page and shows the affected documents."""
from __future__ import annotations

from documents.scan.review.review_case import ReviewCase
from papierkram.documents.scan.grouping.page_accounting import PageAccounting
from papierkram.documents.scan.grouping.scan_plan import ScanPlan


class ScanFixCommandsTest(ReviewCase):
    def setUp(self):
        super().setUp()
        self.plan(["1.1", "1.2", "1.3"], ["2.2"])

    def saved(self) -> ScanPlan:
        return ScanPlan.load(self.store().paths.plan_file)

    def refs(self, plan: ScanPlan, nr: int) -> list[str]:
        by_hash = {}
        for ref, h in self.hash.items():
            by_hash.setdefault(h, ref)
        return [by_hash[h] for h in plan.document(nr).pages]

    def run_ok(self, *argv) -> str:
        code, out, err = self.cli("scan", *argv)
        self.assertEqual(0, code, out + err)
        self.assertIn("Prüfseite:", out)
        self.assertIn("nächste 'papierkram scan lauf'", out)
        self.assertTrue(self.store().paths.review_file.is_file())
        self.assertEqual(sorted(self.REFS), sorted(self.refs_shown(self.page_html())))
        return out

    def run_fails(self, *argv, text: str):
        before = self.store().paths.plan_file.read_bytes()
        code, out, err = self.cli("scan", *argv)
        self.assertNotEqual(0, code)
        self.assertIn(text, out + err)
        self.assertEqual(before, self.store().paths.plan_file.read_bytes())

    def test_trennen(self):
        self.run_fails("trennen", "D9", "1.2", text="D9")
        self.run_fails("trennen", "D1", "7.7", text="7.7")
        self.run_fails("trennen", "D1", "1.1", text="schon die erste Seite")
        out = self.run_ok("trennen", "D1", "1.2")
        self.assertIn("D3: 2 Seite(n) 1.2 (180°), 1.3 (180°)", out)
        plan = self.saved()
        self.assertEqual(["1.1"], self.refs(plan, 1))
        self.assertEqual(["1.2", "1.3"], self.refs(plan, 3))
        self.assertIn('id="D3"', self.page_html())

    def test_verbinden(self):
        self.run_fails("verbinden", "D1", text="mindestens zwei")
        self.run_fails("verbinden", "D1", "D5", text="D5")
        out = self.run_ok("verbinden", "D2", "D1")
        self.assertIn("D2: 4 Seite(n) 2.2 (180°), 1.1 (180°), 1.2 (180°), 1.3 (180°)", out)
        plan = self.saved()
        self.assertIsNone(plan.document(1))
        self.assertNotIn('id="D1"', self.page_html())

    def test_seite(self):
        self.run_fails("seite", "9.9", "--neu", text="9.9")
        self.run_fails("seite", "1.2", "--nach", "D2", "--position", "5", text="Position 5")
        self.run_fails("seite", "1.2", "--drehen", "45", text="Drehung 45")
        self.run_ok("seite", "1.3", "--nach", "D2", "--position", "1")
        self.assertEqual(["1.3", "2.2"], self.refs(self.saved(), 2))
        self.run_ok("seite", "1.2", "--neu")
        self.assertEqual(["1.1"], self.refs(self.saved(), 1))
        self.run_ok("seite", "1.1", "--drehen", "90")
        self.assertIn("gedreht 90°", self.page_html())
        thumbs = self.store().paths.root / "vorschau"
        self.assertTrue(list(thumbs.rglob(f"{self.hash['1.1']}_90_*.jpg")))     # new rotation -> new thumbnail
        self.run_ok("seite", "2.2", "--leer")
        self.run_ok("seite", "1.4", "--inhalt")
        status = PageAccounting(self.store().places(), self.saved())
        self.assertEqual("leer", status.status(self.hash["2.2"]).status)
        self.assertEqual("unklar", status.status(self.hash["1.4"]).status)
        self.assertTrue(status.summary().balanced)

    def test_seite_needs_exactly_one_action(self):
        with self.assertRaises(SystemExit):            # argparse: one of --nach --neu ... is required
            self.cli("scan", "seite", "1.2")
        code, out, err = self.cli("scan", "seite", "1.2", "--neu", "--position", "2")
        self.assertNotEqual(0, code)
        self.assertIn("--position", out + err)

    def test_trenner(self):
        self.run_fails("trenner", "1.2", "V2", text="steht in einem Dokument")
        out = self.run_ok("trenner", "3.1", "V2", "Neuer <Ordner>")
        self.assertIn('Trennblatt 3.1 heißt jetzt V2 "Neuer <Ordner>"', out)
        self.assertIn("D1:", out)
        self.assertIn("Bereich V2", out)
        self.assertIn("erst nach dem nächsten 'papierkram scan lauf'", out)
        self.assertEqual("V2", self.saved().separator(self.hash["3.1"]).code)
        html = self.page_html()
        self.assertIn("Neuer &lt;Ordner&gt;", html)
