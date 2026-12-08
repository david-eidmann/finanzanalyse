"""Reading the review page's download: the browser format (fixture) round trip into scan/anmerkungen.json,
unknown pages and broken entries reported, another store refused, the same file twice adds nothing."""
from __future__ import annotations

import json

from documents.scan.annotations.annotation_case import FIXTURE, AnnotationCase
from papierkram.documents.scan.annotations.annotation import Annotation
from papierkram.documents.scan.annotations.annotation_marks import AnnotationMarks
from papierkram.documents.scan.review.marking_assets import MarkingAssets


class AnnotationImportTest(AnnotationCase):
    def test_fixture_round_trip(self):
        data = self.json_of("einlesen", str(self.fixture()))
        new = {(a["marke"], a["seite"], a["wert"], a["text"]) for a in data["neu"]}
        h = self.hash
        self.assertEqual({("inhalt", h["1.4"], "", ""), ("drehen", h["1.4"], "180", ""),
                          ("anmerkung", h["1.4"], "", "Rückseite mit Stempel"),
                          ("trenner", h["3.1"], "V2", "Vogler Ordner"),
                          ("anmerkung", h["1.1"], "", "Titel stimmt nicht")}, new)
        stored = self.stored()
        self.assertEqual(["A1", "A2", "A3", "A4", "A5"], [a.id for a in stored.annotations])
        self.assertTrue(all(a.state == "offen" and a.source == "scan_anmerkungen_2026-12-08_2210.json"
                            and a.read_at and a.set_at.startswith("2026-12-08") for a in stored.annotations))
        document = next(a for a in stored.annotations if a.target == "dokument")
        self.assertEqual((1, ""), (document.document, document.ref))
        self.assertEqual("D1", "D%d" % data["neu"][-1]["ort"]["dokument"])
        # the store file reads back to the same marks
        again = self.stored()
        self.assertEqual([a.to_dict() for a in stored.annotations], [a.to_dict() for a in again.annotations])
        self.assertEqual(1, len(again.files))

    def test_same_file_twice_adds_nothing(self):
        path = self.fixture()
        self.ok("einlesen", str(path))
        before = self.store().paths.annotations_file.read_bytes()
        out = self.ok("einlesen", str(path))
        self.assertIn("0 neue Anmerkung(en) eingelesen, 5 schon bekannt", out)
        self.assertIn("schon am", out)
        self.assertEqual(5, len(self.stored().annotations))
        self.assertEqual(1, len(self.stored().files))
        # a later download with the same marks plus one new: only the new one comes in
        later = self.export([self.page("1.4", marken={"inhalt": True, "drehen": 180}, anmerkung="Rückseite mit Stempel"),
                             self.page("1.2", marken={"ok": True})])
        data = self.json_of("einlesen", str(later))
        self.assertEqual(["ok"], [a["marke"] for a in data["neu"]])
        self.assertEqual(3, data["bekannt"])
        self.assertNotEqual(before, self.store().paths.annotations_file.read_bytes())

    def test_unknown_pages_and_broken_entries_are_reported(self):
        path = self.export([self.page("1.2", marken={"leer": True}),
                            {"ziel": "seite", "seite": "ab" * 32, "ref": "9.9", "zeit": "x", "marken": {"leer": True}},
                            self.page("1.3", marken={"zauber": True}),
                            self.page("1.3", marken={"drehen": 45}),
                            {"ziel": "dokument", "seite": "@1.1", "dokument": 1, "zeit": "x", "marken": {"leer": True}}])
        code, out, err = self.cli("scan", "anmerkungen", "einlesen", str(path))
        self.assertEqual(0, code, out + err)
        text = out + err
        self.assertIn("1 neue Anmerkung(en) eingelesen", text)
        self.assertIn("Seite 9.9", text)
        self.assertIn("nicht im Seitenspeicher", text)
        self.assertIn("Eintrag 3: Marke 'zauber' unbekannt", text)
        self.assertIn("Eintrag 4: Marke 'drehen': Wert 45", text)
        self.assertIn("Eintrag 5: an einem Dokument gibt es nur die Anmerkung", text)
        self.assertEqual(4, self.stored().files[0]["unbekannt"])

    def test_a_wrong_ref_is_moved_to_the_page_of_the_hash(self):
        data = self.json_of("einlesen", str(self.export([dict(self.page("1.2", marken={"leer": True}), ref="7.7")])))
        self.assertEqual("1.2", data["neu"][0]["ref"])
        self.assertTrue(any("liegt unter 1.2" in n for n in data["hinweise"]))

    def test_broken_files_and_other_stores_are_refused(self):
        bad = self.tmp / "kaputt.json"
        bad.write_text("{nicht json", encoding="utf-8")
        for path, text in ((bad, "nicht lesbar"),
                           (self.export([], name="a.json", format="etwas"), "keine Datei der Prüfseite"),
                           (self.export([], name="b.json", version=2), "Version 2"),
                           (self.export([], name="c.json", stapel="000000000000"), "anderen Scan-Speicher"),
                           (self.tmp / "fehlt.json", "gibt es nicht")):
            code, out, err = self.cli("scan", "anmerkungen", "einlesen", str(path))
            self.assertEqual(1, code)
            self.assertIn(text, out + err)
        self.assertFalse(self.store().paths.annotations_file.exists())

    def test_dry_run_saves_nothing(self):
        out = self.ok("einlesen", str(self.fixture()), "--dry-run")
        self.assertIn("5 neue Anmerkung(en) würde einlesen", out)
        self.assertFalse(self.store().paths.annotations_file.exists())

    def test_the_script_writes_the_fixture_format(self):
        """no browser in the tests: the script must name exactly the keys the fixture (and AnnotationFile) use"""
        script = MarkingAssets.SCRIPT
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for key in list(fixture) + ["ziel", "seite", "ref", "zeit", "marken", "trenner", "kuerzel", "text",
                                    "anmerkung", "dokument"]:
            self.assertIn(key, script)
        self.assertIn("format: 'papierkram-scan-anmerkungen', version: 1", script)
        self.assertIn("'scan_anmerkungen_'", script)
        self.assertIn("a.download = name", script)
        self.assertNotIn("fetch(", script)
        # the identity the script builds for a page mark and a document note: Annotation.identity_of
        self.assertIn("'p:' + e.seite + '|' + e.ref + '|'", script)
        self.assertIn("base + m + '|' + (v === true ? '' : String(v)) + '|'", script)
        self.assertIn("'d:' + e.seite + '||anmerkung||'", script)
        self.assertEqual("p:H|1.2|leer||", Annotation.identity_of("seite", "H", "1.2", "leer", "", ""))
        self.assertEqual("p:H|1.2|drehen|90|", Annotation.identity_of("seite", "H", "1.2", "drehen", "90", ""))
        self.assertEqual("p:H|1.2|trenner|V1|Text", Annotation.identity_of("seite", "H", "1.2", "trenner", "V1", "Text"))
        self.assertEqual("d:H||anmerkung||x", Annotation.identity_of("dokument", "H", "", "anmerkung", "", "x"))
        self.assertIn("base + 'trenner|' + trim(e.trenner.kuerzel) + '|' + trim(e.trenner.text)", script)
        # every mark of the central set is offered to the page; the script has no list of its own
        self.assertEqual([m.name for m in AnnotationMarks.MARKS], [m["name"] for m in AnnotationMarks.to_page()])
        for name in ("leer", "inhalt", "neu", "zum_vorigen", "dublette", "drehen", "nochmal_lesen", "ok"):
            self.assertNotIn(f"'{name}'", script)
