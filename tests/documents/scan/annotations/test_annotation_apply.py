"""From marks to the plan: the order of the steps, conflicts, 'nothing to do', applying through the plan editor
(the classes of 'scan seite|trennen|verbinden|trenner'), --nur, ticking off by the agent."""
from __future__ import annotations

from documents.scan.annotations.annotation_case import AnnotationCase
from papierkram.documents.scan.grouping.page_accounting import PageAccounting
from papierkram.documents.scan.grouping.scan_plan import ScanPlan


class AnnotationApplyTest(AnnotationCase):
    def read(self, *entries, name="scan_anmerkungen_2026-12-08_2300.json") -> dict:
        return self.json_of("einlesen", str(self.export(list(entries), name=name)))

    def saved(self) -> ScanPlan:
        return ScanPlan.load(self.store().paths.plan_file)

    def refs(self, nr: int) -> list[str]:
        first = {}
        for ref, h in self.hash.items():
            first.setdefault(h, ref)
        return [first[h] for h in self.saved().document(nr).pages]

    def test_plan_order_and_mapping(self):
        self.read(self.page("2.2", marken={"zum_vorigen": True}), self.page("1.3", marken={"neu": True}),
                  self.page("1.4", marken={"inhalt": True, "zum_vorigen": True}),
                  self.page("3.1", trenner={"kuerzel": "V2", "text": "Vogler Ordner"}),
                  self.page("1.1", marken={"neu": True, "drehen": 90}),
                  self.page("2.3", marken={"nochmal_lesen": True}, anmerkung="bitte genau lesen"))
        before = self.store().paths.plan_file.read_bytes()
        plan = self.json_of("plan")
        self.assertEqual(before, self.store().paths.plan_file.read_bytes())          # a preview changes nothing
        steps = [(s["seite"], s["marke"], s["ergebnis"], s["text"]) for s in plan["schritte"]]
        cmd = "papierkram scan "
        self.assertEqual([
            ("1.1", "drehen", "schritt", cmd + "seite 1.1 --drehen 90"),
            ("1.1", "neu", "nichts", "beginnt schon D1"),
            ("1.3", "neu", "schritt", cmd + "trennen D1 1.3"),
            ("1.4", "inhalt", "schritt", cmd + "seite 1.4 --inhalt"),
            ("1.4", "zum_vorigen", "schritt", cmd + "seite 1.4 --nach D3"),
            ("2.2", "zum_vorigen", "schritt", cmd + "verbinden D3 D2"),       # 2.1 is a duplicate of 1.1: skipped
            ("3.1", "trenner", "schritt", cmd + 'trenner 3.1 V2 "Vogler Ordner"')], steps)
        self.assertEqual({"nochmal_lesen", "anmerkung"}, {a["marke"] for a in plan["fuer_den_agenten"]})
        self.assertEqual([], plan["konflikte"])

        out = self.ok("anwenden", "--ja")
        self.assertIn("6 Schritt(e) aus deinen Anmerkungen ausgeführt", out)
        self.assertIn("nächste 'papierkram scan lauf'", out)
        saved = self.saved()
        self.assertEqual(["1.1", "1.2"], self.refs(1))
        self.assertEqual(["1.3", "1.4", "2.2"], self.refs(3))
        self.assertIsNone(saved.document(2))
        self.assertEqual(("V2", "Vogler Ordner"), (saved.separator(self.hash["3.1"]).code,
                                                   saved.separator(self.hash["3.1"]).text))
        self.assertEqual(90, saved.disposition(self.hash["1.1"]).rotation)
        self.assertTrue(PageAccounting(self.store().places(), saved).summary().balanced)
        stored = {(a.ref, a.mark): a for a in self.stored().annotations}
        self.assertEqual(("umgesetzt", cmd + "verbinden D3 D2"), (stored["2.2", "zum_vorigen"].state,
                                                                  stored["2.2", "zum_vorigen"].step))
        self.assertEqual("nichts zu tun: beginnt schon D1", stored["1.1", "neu"].step)
        self.assertEqual("offen", stored["2.3", "anmerkung"].state)
        # the page shows them done, with the step
        html = self.page_html()
        self.assertIn('class="an an-umgesetzt"', html)
        self.assertIn("verbinden D3 D2", html)
        self.assertIn('class="an an-offen"', html)
        # nothing left to apply: a second run does nothing
        again = self.json_of("plan")
        self.assertEqual([], again["schritte"])
        self.assertEqual(2, len(again["fuer_den_agenten"]))

    def test_conflicts_are_reported_and_not_applied(self):
        self.read(self.page("1.2", marken={"leer": True, "neu": True, "drehen": 90}),
                  self.page("1.3", marken={"ok": True, "leer": True}), self.page("2.2", marken={"drehen": 90}))
        self.read(self.page("2.2", marken={"drehen": 180}), self.page("1.1", marken={"ok": True}), name="zwei.json")
        plan = self.json_of("plan")
        reasons = sorted((c["seite"], c["grund"]) for c in plan["konflikte"])
        self.assertEqual([("1.2", "'leer' und 'neu' widersprechen sich"),
                          ("1.3", "'leer' und 'ok' widersprechen sich"),
                          ("2.2", "drehen zweimal verschieden: 180 / 90")], reasons)
        self.assertEqual([("1.2", "drehen")], [(s["seite"], s["marke"]) for s in plan["schritte"]])
        self.assertEqual(1, len(plan["geprueft"]))
        self.ok("anwenden", "--ja")
        saved = self.saved()
        self.assertEqual(["1.1", "1.2", "1.3"], self.refs(1))                 # neither leer nor neu applied
        self.assertIsNone(saved.disposition(self.hash["2.2"]))
        states = {(a.ref, a.mark, a.value): a.state for a in self.stored().annotations}
        self.assertEqual("umgesetzt", states["1.1", "ok", ""])
        self.assertEqual("offen", states["1.2", "leer", ""])
        self.assertEqual("offen", states["2.2", "drehen", "180"])

    def test_failed_step_stays_open_and_nur_selects(self):
        data = self.read(self.page("1.1", marken={"zum_vorigen": True}), self.page("2.2", marken={"leer": True}),
                         self.page("1.2", marken={"leer": True}))
        ids = {a["ref"]: a["id"] for a in data["neu"]}
        out = self.ok("anwenden", "--nur", ids["2.2"])
        self.assertIn("Vorschau", out)
        self.assertIn("seite 2.2 --leer", out)
        self.assertNotIn("seite 1.2 --leer", out)
        self.ok("anwenden", "--nur", ids["2.2"], "--ja")
        self.assertIsNone(self.saved().document(2))
        self.assertEqual(["1.1", "1.2", "1.3"], self.refs(1))
        out = self.ok("anwenden", "--ja")
        self.assertIn("geht nicht: vor Seite 1.1 steht kein Dokument", out)
        states = {a.ref: a.state for a in self.stored().annotations}
        self.assertEqual({"1.1": "offen", "2.2": "umgesetzt", "1.2": "umgesetzt"}, states)
        code, out, err = self.cli("scan", "anmerkungen", "anwenden", "--nur", ids["2.2"], "--ja")
        self.assertEqual(1, code)
        self.assertIn("nicht mehr offen", out + err)

    def test_erledigt_and_liste(self):
        self.json_of("einlesen", str(self.fixture()))
        listed = self.json_of("liste")
        self.assertEqual(5, len(listed["anmerkungen"]))
        place = {a["id"]: a["ort"] for a in listed["anmerkungen"]}
        self.assertEqual({"bekannt": True, "ref": "1.4", "stapel": 1, "seite": 4, "status": "leer", "dokument": None,
                          "titel": ""}, {k: v for k, v in place["A1"].items() if k != "stapel_datei"})
        self.assertEqual(1, place["A5"]["dokument"])
        out = self.ok("erledigt", "A5", "--notiz", "Titel im Archiv berichtigt")
        self.assertIn("1 Anmerkung(en) umgesetzt", out)
        self.ok("erledigt", "a3", "--verworfen", "--notiz", "Seite ist wirklich leer")
        stored = {a.id: a for a in self.stored().annotations}
        self.assertEqual(("umgesetzt", "Titel im Archiv berichtigt"), (stored["A5"].state, stored["A5"].step))
        self.assertEqual(("verworfen", "Seite ist wirklich leer"), (stored["A3"].state, stored["A3"].note))
        self.assertEqual(3, len(self.json_of("liste")["anmerkungen"]))
        self.assertEqual(5, len(self.json_of("liste", "--alle")["anmerkungen"]))
        text = self.ok("liste", "--alle")
        self.assertIn("A5 umgesetzt: Anmerkung: „Titel stimmt nicht“ - Dokument D1", text)
        for argv, message in ((("erledigt", "A5"), "nicht mehr offen"), (("erledigt", "A99"), "A99 gibt es nicht")):
            code, out, err = self.cli("scan", "anmerkungen", *argv)
            self.assertEqual(1, code)
            self.assertIn(message, out + err)
        html = self.page_html()
        self.assertIn('class="an an-verworfen"', html)
        self.assertIn("Titel im Archiv berichtigt", html)
