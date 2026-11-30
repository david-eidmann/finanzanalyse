"""The paper is shown once: liste, suche, fristen, Akten counts hide a linked version, its main carries
the note and stands for the whole paper (computed when reading: tags, Akten, deadlines of all files);
--mit-fassungen shows all; tag/akte act on the named file only; the dubletten command."""
import datetime as dt

from finanzanalyse.documents.akte_documents import AkteDocuments
from documents.versions.versions_case import VersionsCase


class ViewsTest(VersionsCase):
    def setUp(self):
        super().setUp()
        self.digital, self.scan = self.digital_and_scan(
            tags=("rechnung",), akten=("haus/beispiel_strom",), faellig=dt.date(2026, 12, 20),
            handlungsbedarf="Abschlag prüfen")
        code, _, err = self.finanz("dokumente", "dubletten", "verknuepfen", self.digital.sha256[:8],
                                   self.scan.sha256[:8])
        self.assertEqual(code, 0, err)

    def test_liste_shows_the_paper_once_with_a_note(self):
        rows = self.run_json("liste")
        self.assertEqual([r["id"] for r in rows], [self.digital.sha256])
        self.assertEqual(rows[0]["anzahl_fassungen"], 1)
        code, out, _ = self.finanz("dokumente", "liste")
        self.assertIn("(+1 Fassung)", out)
        everything = self.run_json("liste", "--mit-fassungen")
        self.assertEqual({r["id"] for r in everything}, {self.digital.sha256, self.scan.sha256})
        self.assertEqual(next(r for r in everything if r["id"] == self.scan.sha256)["hauptdokument"],
                         self.digital.sha256)

    def test_a_hit_in_the_version_shows_the_main(self):
        result = self.run_json("suche", "EINGEGANGEN")       # only the scan's stamp line has it
        self.assertEqual([(h["id"], h["gefunden_in_fassung"]) for h in result["treffer"]],
                         [(self.digital.sha256, self.scan.sha256)])
        both = self.run_json("suche", "Grundgebühr", "--mit-fassungen")
        self.assertEqual({h["id"] for h in both["treffer"]}, {self.digital.sha256, self.scan.sha256})
        once = self.run_json("suche", "Grundgebühr")
        self.assertEqual([h["id"] for h in once["treffer"]], [self.digital.sha256])

    def test_deadlines_are_never_doubled_and_name_the_file_that_carries_them(self):
        entries = self.run_json("fristen", "--alle", "--stichtag", "2026-11-29")
        self.assertEqual(sorted((e["id"], e["art"], e["hauptdokument"]) for e in entries),
                         sorted([(self.scan.sha256, "faellig", self.digital.sha256),
                                 (self.scan.sha256, "handlungsbedarf", self.digital.sha256)]))
        self.assertEqual([d["id"] for d in self.run_json("liste", "--offen")], [self.digital.sha256])

    def test_akte_counts_each_paper_once_but_resolves_the_version_file(self):
        self.session()
        docs = AkteDocuments.of(AkteDocuments.by_akte(self.db), "haus/beispiel_strom")
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs.resolve("Scan_0007.pdf").sha256, self.scan.sha256)

    def test_tag_and_akte_act_on_the_named_file_only(self):
        code, out, err = self.finanz("dokumente", "tag", "add", self.scan.sha256[:8], "erledigt")
        self.assertEqual(code, 0, err)
        code, out, err = self.finanz("dokumente", "akte", self.scan.sha256[:8], "haus/anderes")
        self.assertEqual(code, 0, err)
        main, version = self.doc(self.digital), self.doc(self.scan)
        self.assertNotIn("erledigt", main.tag_keys)
        self.assertIn("erledigt", version.tag_keys)
        self.assertIn("haus/anderes", version.akten)
        self.assertEqual([d["id"] for d in self.run_json("liste", "--akte", "haus/anderes")], [self.digital.sha256])
        self.assertEqual(self.run_json("fristen", "--stichtag", "2026-11-29"), [], "the scan's items are ticked off")
        code, out, _ = self.finanz("dokumente", "tag", "remove", self.digital.sha256[:8], "erledigt")
        self.assertIn(f"tag remove {self.scan.sha256[:8]} erledigt", out, "names the file that carries the tag")

    def test_zeige_shows_the_link_both_ways(self):
        main = self.run_json("zeige", self.digital.sha256[:8])
        self.assertEqual(main["fassungen"], [self.scan.sha256])
        version = self.run_json("zeige", self.scan.sha256[:8])
        self.assertEqual(version["fassung_von"], self.digital.sha256)


class DublettenCommandTest(VersionsCase):
    def test_liste_suchen_trennen_verknuepfen(self):
        digital, scan = self.digital_and_scan()
        listing = self.run_json("dubletten")
        self.assertEqual(len(listing["sicher_noch_nicht_verknuepft"]), 1)
        command = f"finanz dokumente dubletten verknuepfen {digital.sha256[:8]} {scan.sha256[:8]}"
        for argv in (("suchen", "--dry-run"), ("suchen",)):
            code, out, err = self.finanz("dokumente", "dubletten", *argv)
            self.assertEqual(code, 0, err)
            self.assertIn("nichts verknüpft", out)
            self.assertIn("Sicher dasselbe Papier, noch nicht verknüpft (1)", out)
            self.assertIn(command, out, "names the exact command to link by hand")
            self.assertFalse(self.doc(scan).is_version, "suchen never links")
        searched = self.run_json("dubletten", "suchen")
        self.assertIn("nichts verknüpft", searched["hinweis"])
        self.assertEqual([p["befehle"]["verknuepfen"] for p in searched["sicher_noch_nicht_verknuepft"]], [command])
        code, out, err = self.finanz(*command.split()[1:])
        self.assertEqual(code, 0, err)
        code, out, _ = self.finanz("dokumente", "dubletten")
        self.assertIn("Papiere mit Fassungen (1)", out)
        code, out, err = self.finanz("dokumente", "dubletten", "trennen", scan.sha256[:8], digital.sha256[:8])
        self.assertEqual(code, 0, err)
        self.assertIn("keine Fassung von", out)
        code, _, err = self.finanz("dokumente", "dubletten", "verknuepfen", digital.sha256[:8], scan.sha256[:8])
        self.assertEqual(code, 1)
        self.assertIn("--trotzdem", err)
        code, out, err = self.finanz("dokumente", "dubletten", "verknuepfen", digital.sha256[:8], scan.sha256[:8],
                                     "--trotzdem")
        self.assertEqual(code, 0, err)
        self.assertIn("verknüpft", out)

    def test_wrong_arguments(self):
        code, _, err = self.finanz("dokumente", "dubletten", "trennen", "abcd")
        self.assertEqual(code, 1)
        self.assertIn("braucht 2", err)
        code, _, err = self.finanz("dokumente", "dubletten", "liste", "--dry-run")
        self.assertEqual(code, 1)

    def test_suchen_back_fills_the_fingerprint_from_the_text_layer(self):
        text = ("Bescheid über die Grundsteuer. " * 12).strip()
        first = self.put(text.encode("utf-8"), text=text, name="bescheid.txt")
        second = self.put(text.replace(". ", ".\r\n").encode("utf-8"), text=text, name="kopie.txt")
        before = {p: p.read_bytes() for p in (first.sidecar_path, second.sidecar_path)}
        dry = self.run_json("dubletten", "suchen", "--dry-run")
        self.assertEqual(len(dry["textabdruck_ergaenzt"]), 2)
        self.assertEqual(len(dry["sicher_noch_nicht_verknuepft"]), 1)
        self.assertEqual({p: p.read_bytes() for p in before}, before, "--dry-run writes nothing")
        real = self.run_json("dubletten", "suchen")
        self.assertEqual([v["grund"].split(",")[0] for v in real["sicher_noch_nicht_verknuepft"]],
                         ["gleicher Textabdruck"])
        self.assertFalse(self.doc(second).is_version, "only the textabdruck is written, nothing linked")
        self.assertTrue(self.doc(first).text_fingerprint)
        self.assertEqual(self.doc(first).text_fingerprint, self.doc(second).text_fingerprint)
