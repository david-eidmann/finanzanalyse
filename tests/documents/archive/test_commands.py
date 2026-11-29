"""The eight 'finanz dokumente ...' commands end to end (CliCase), text and --json. The tag catalogue
is the committed regeln/tags.toml (arbeit umfasst gärtnerei and coramaps)."""
import datetime as dt
import hashlib
import io
import json
from unittest import mock

from documents.archive.archive_case import ArchiveCase, full_header
from documents.archive.test_tag_service import content
from finanzanalyse.documents.archive.sidecar import Sidecar

A = b"%PDF-1.4 erfundene Jahresabrechnung"
SHA_A = hashlib.sha256(A).hexdigest()


class DokumenteCommandsTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.a = self.store.add(self.source(A), full_header(A), "Abrechnung Strom 2026, Zählerstand 4711.\n",
                                "beispielwerke-strom")
        self.b = self.put(content(1), slug="gaertnerei-lieferung", titel="Lieferschein", absender="Beispiel Baumschule",
                          tags=("Gärtnerei",), datum=dt.date(2026, 3, 1), text="Stauden geliefert.")
        self.c = self.put(content(2), slug="notiz", name="notiz.txt", titel="Notiz", datum=dt.date(2025, 5, 5))

    def ok(self, *argv) -> str:
        code, out, err = self.finanz("dokumente", *argv)
        self.assertEqual(code, 0, out + err)
        return out

    def fails(self, *argv) -> str:
        code, out, err = self.finanz("dokumente", *argv)
        self.assertNotEqual(code, 0, out)
        return out + err

    def usage_error(self, *argv):
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as cm:
            self.finanz("dokumente", *argv)
        self.assertEqual(cm.exception.code, 2)

    def js(self, *argv):
        return json.loads(self.ok(*argv, "--json"))

    # --- reindex -------------------------------------------------------------------------------------
    def test_reindex(self):
        out = self.ok("reindex")
        self.assertIn("3 Dokument(e) im Index, 3 Begleitdatei(en) gelesen, 1 Problem(e)", out)
        self.assertIn("haus/beispiel_strom unbekannt", out)
        code, out, _ = self.finanz("dokumente", "reindex", "--pruefen", "--json")
        self.assertEqual(code, 1, "--pruefen is a check: a problem fails it")
        data = json.loads(out)
        self.assertEqual(set(data), {"dokumente", "gelesen", "entfernt", "verknuepfungen_nachgezogen", "probleme"})
        self.assertEqual([p["art"] for p in data["probleme"]], ["akte"])
        self.a.original_path.write_bytes(A.upper())
        self.assertIn("Inhalt verändert", self.fails("reindex", "--pruefen"))

    # --- liste ---------------------------------------------------------------------------------------
    def test_liste(self):
        out = self.ok("liste")
        self.assertIn("Gunnar, 3 Dokument(e):", out)
        self.assertLess(out.index("Notiz"), out.index("Lieferschein"), "oldest first")
        self.assertIn(f"{SHA_A[:8]}  14.11.2026  Beispielwerke GmbH - Jahresabrechnung Strom 2026", out)
        out = self.ok("liste", "--tag", "arbeit")
        self.assertIn("Schlagwort arbeit (mit gärtnerei, coramaps)", out)
        self.assertIn("Lieferschein", out)
        self.assertNotIn("Notiz", out)
        data = self.js("liste", "--akte", "haus/beispiel_strom")
        self.assertEqual([d["id"] for d in data], [SHA_A])
        self.assertEqual(data[0]["referenzen"], [{"art": "Kundennummer", "wert": "K-000123"},
                                                 {"art": "Rechnungsnummer", "wert": "R 42/2026"}])
        self.assertEqual(data[0]["tags"], ["rechnung", "ausstehend", "haus"])
        self.assertEqual([d["id"] for d in self.js("liste", "--offen")], [SHA_A])
        self.assertEqual(self.js("liste", "--tag", "verein"), [])
        self.assertIn("kein Dokument im Archiv (Schlagwort verein)", self.ok("liste", "--tag", "verein"))
        self.assertIn("Bereich", self.fails("liste", "--akte", "quatsch/x"))

    def test_liste_picks_up_hand_edits(self):
        self.ok("liste")
        Sidecar(self.c.header.replace(titel="Von Hand"), self.c.text).write(self.c.sidecar_path)
        self.assertIn("Von Hand", self.ok("liste"))

    # --- zeige ---------------------------------------------------------------------------------------
    def test_zeige(self):
        out = self.ok("zeige", SHA_A[:6])
        self.assertIn("Gunnar, Jahresabrechnung Strom 2026", out)
        self.assertIn("123,45 €", out)
        self.assertIn("Kundennummer", out)
        self.assertNotIn("Zählerstand", out)
        self.assertIn("Zählerstand 4711", self.ok("zeige", self.a.original_path.name, "--text"))
        data = self.js("zeige", self.a.sidecar_path.name, "--text")
        self.assertEqual((data["id"], data["verknuepfungen"], data["text"]),
                         (SHA_A, [], "Abrechnung Strom 2026, Zählerstand 4711.\n"))
        self.assertEqual(data["pfad"], self.a.index_path)

    def test_zeige_shows_links(self):
        t = self.booking()
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (self.a.index_path, SHA_A, t))
        self.assertIn(f"#{t} (manual)", self.ok("zeige", SHA_A[:8]))

    def test_unknown_and_ambiguous_ref(self):
        self.assertIn("Kein Dokument 'ffffffff'", self.fails("zeige", "ffffffff"))
        self.assertIn("mindestens 4", self.fails("zeige", "ab"))
        self.assertIn("Kein Dokument", self.fails("zeige", "gibt-es-nicht.pdf"))
        # two documents whose ids share a prefix
        shas = {}
        n = 10
        while True:
            key = hashlib.sha256(content(n)).hexdigest()[:4]
            if key in shas:
                break
            shas[key] = n
            n += 1
        self.put(content(shas[key]), slug="erstes")
        self.put(content(n), slug="zweites")
        out = self.fails("zeige", key)
        self.assertIn("mehrdeutig", out)
        for cmd in (("tag", "add", key, "x"), ("akte", key, "haus/x")):
            self.assertIn("mehrdeutig", self.fails(*cmd))

    # --- tag / tags ----------------------------------------------------------------------------------
    def test_tag_add_remove(self):
        out = self.ok("tag", "add", SHA_A[:8], "Erledigt", "Haus", "Holzofen")
        self.assertIn("erledigt, holzofen gesetzt (neu: holzofen)", out)
        self.assertIn("hatte schon: Haus", out)
        self.assertEqual(Sidecar.read(self.a.sidecar_path).header.tags,
                         ("rechnung", "ausstehend", "haus", "erledigt", "holzofen"))
        self.assertEqual(self.js("liste", "--tag", "holzofen")[0]["id"], SHA_A)
        out = self.ok("tag", "remove", SHA_A[:8], "holzofen", "verein")
        self.assertIn("holzofen entfernt", out)
        self.assertIn("hatte nicht: verein", out)
        self.usage_error("tag", "setzen", SHA_A[:8], "x")

    def test_tags_and_rename(self):
        self.put(content(3), slug="zwei", tags=("gaertnerei", "Holzofen"))
        rows = {r["schluessel"]: r for r in self.js("tags")}
        self.assertEqual(rows["gaertnerei"]["anzahl"], 2)
        self.assertEqual(rows["gaertnerei"]["schreibweisen"], ["Gärtnerei", "gaertnerei"])
        self.assertTrue(rows["gaertnerei"]["bekannt"])
        self.assertEqual((rows["holzofen"]["bekannt"], rows["holzofen"]["name"]), (False, "Holzofen"))
        self.assertEqual(rows["verein"]["anzahl"], 0)
        out = self.ok("tags")
        self.assertIn("1 neu", out)
        self.assertRegex(out, r"Holzofen\s+1\s+neu")
        out = self.ok("tags", "umbenennen", "Gaertnerei", "gärtnerei")
        self.assertIn("2 Begleitdatei(en) geändert", out)
        rows = {r["schluessel"]: r for r in self.js("tags")}
        self.assertEqual(rows["gaertnerei"]["schreibweisen"], ["gärtnerei"])
        out = self.ok("tags", "umbenennen", "Gärtnerei", "eigenbetrieb")
        self.assertIn("regeln/tags.toml nennt 'gärtnerei' noch", out)
        self.assertIn("genau zwei", self.fails("tags", "umbenennen", "x"))
        self.usage_error("tags", "x")

    # --- suche ---------------------------------------------------------------------------------------
    def test_suche(self):
        out = self.ok("suche", "Stauden")
        self.assertIn("1 Treffer - Stufe 1: Schlagwörter und alle Suchwörter", out)
        self.assertIn("[Stauden]", out)
        out = self.ok("suche", "Staud", "--tag", "arbeit")
        self.assertIn("Stufe 2", out)
        self.assertIn("Schlagwort arbeit (mit gärtnerei, coramaps)", out)
        self.assertIn("nichts gefunden", self.ok("suche", "Raumschiff"))
        data = self.js("suche", "Zählerstand")
        self.assertEqual((data["stufe"], data["versucht"], data["treffer"][0]["id"]), (1, [1], SHA_A))
        self.assertIn("ausschnitt", data["treffer"][0])
        odd = self.js("suche", '"AND', "NEAR(", "--tag", "haus")       # no crash; step 4 needs all words
        self.assertEqual((odd["stufe"], odd["versucht"]), (None, [1, 2, 3, 4]))
        self.assertEqual(self.js("suche", "--tag", "haus")["stufe"], 1)
        self.assertIn("Suchwörter", self.fails("suche"))

    # --- fristen -------------------------------------------------------------------------------------
    def test_fristen(self):
        out = self.ok("fristen", "--stichtag", "2026-12-10")
        self.assertIn("2 Einträge (Stand 10.12.2026), 1 überfällig", out)
        self.assertIn("ÜBERFÄLLIG 01.12.2026", out)
        data = self.js("fristen", "--stichtag", "2026-11-01")
        self.assertEqual([(e["art"], e["ueberfaellig"]) for e in data], [("faellig", False), ("frist", False)])
        self.assertEqual(set(data[0]), {"id", "datei", "art", "datum", "text", "status", "erledigt",
                                        "bei_eingang_verstrichen", "ueberfaellig", "titel", "absender",
                                        "betrag_cent", "hauptdokument"})
        self.ok("tag", "add", SHA_A[:8], "bezahlt")
        self.assertEqual([e["art"] for e in self.js("fristen", "--stichtag", "2026-12-10")], ["frist"])
        self.ok("tag", "add", SHA_A[:8], "erledigt")
        self.assertIn("nichts offen", self.ok("fristen"))
        self.assertEqual([e["erledigt"] for e in self.js("fristen", "--alle")], [True, True])
        self.assertIn("JJJJ-MM-TT", self.fails("fristen", "--stichtag", "morgen"))

    # --- akte ----------------------------------------------------------------------------------------
    def test_akte(self):
        out = self.ok("akte", self.b.original_path.name, "haus/beispiel_strom")
        self.assertIn("gehört jetzt zur Akte haus/beispiel_strom", out)
        self.assertIn("nicht im Akten-Index", out)
        self.assertEqual(Sidecar.read(self.b.sidecar_path).header.akten, ("haus/beispiel_strom",))
        self.assertIn("schon", self.ok("akte", self.b.original_path.name, "haus/beispiel_strom"))
        self.assertEqual(len(self.js("liste", "--akte", "haus/beispiel_strom")), 2)
        self.assertIn("nicht mehr", self.ok("akte", self.b.original_path.name, "haus/beispiel_strom", "--entfernen"))
        self.assertIn("nichts geändert", self.ok("akte", self.b.original_path.name, "haus/beispiel_strom", "--entfernen"))
        self.assertEqual(Sidecar.read(self.b.sidecar_path).header.akten, ())
        self.assertIn("Bereich", self.fails("akte", self.b.original_path.name, "quatsch/x"))
        self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('haus/beispiel_strom', 'haus', 'Strom')")
        self.assertNotIn("Akten-Index", self.ok("akte", self.b.original_path.name, "haus/beispiel_strom"))
