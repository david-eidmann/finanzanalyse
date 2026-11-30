import datetime as dt
import json
import unittest

from documents.akten_case import HAUSRAT, STROM, AktenCase

TODAY = "2026-11-27"


class AktenCommandsTest(AktenCase):
    """end to end through the CLI against the invented tree and archive of AktenCase
    ('akten add' is covered with the intake in test_akten_add.py)"""

    def json_of(self, *argv):
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_sync_reports_problems_and_legacy_folders(self):
        code, out, err = self.cli("akten", "sync")
        self.assertEqual(code, 0, err)
        self.assertIn("2 Akten (1 mit akte.toml), 6 Dokument(e) im Archiv (davon 5 in Akten), 6 Probleme", out)
        self.assertIn(f"{STROM}: 'papierkram akten new {STROM}'", out)
        self.assertIn(f"akten/{HAUSRAT}/brief.pdf: Dokumente gehören ins Archiv: 'papierkram dokumente intake <Datei> "
                      f"--akte {HAUSRAT}'", out)
        self.assertIn("Dokument im Archiv nennt eine Akte, die es nicht gibt (1):", out)
        self.assertIn("Alte Dokumentordner in akten/ (Hinweis, kein Fehler):", out)
        self.assertIn("akten/_unsortiert: 1 Datei(en) noch nicht im Archiv - 'papierkram dokumente uebernehmen'", out)
        self.assertIn(f"akten/{STROM}/dokumente: 1 Datei(en) schon im Archiv - kann aus git entfernt werden", out)

    def test_list_shows_deadlines_and_premium(self):
        rows = {r["akte"]: r for r in self.json_of("akten", "list", "--json", "--stichtag", TODAY)}
        h = rows[HAUSRAT]
        self.assertEqual(h["kuendigung"], {"zum": "2027-03-31", "spaetestens": "2026-12-31", "jederzeit": False})
        self.assertEqual(h["naechste_frist"]["datum"], "2026-12-15")
        self.assertEqual(h["beitrag"]["betrag_cents"], 13050)
        self.assertEqual((h["dokumente"], h["status"]), (3, "aktiv"))
        rechnung = self.docs["rechnung"]
        self.assertEqual([(f["id"], f["datum"], f["text"], f["ueberfaellig"]) for f in h["dokument_fristen"]],
                         [(rechnung.sha256, "2027-01-10", "Widerspruch gegen Beitrag", False)])   # erledigt: gone
        self.assertEqual((rows[STROM]["dokumente"], rows[STROM]["dokument_fristen"]), (1, []))
        self.assertFalse(rows[STROM]["akte_toml"])
        code, out, _ = self.cli("akten", "list", "--stichtag", TODAY)
        self.assertIn("130,50 € jährlich", out)
        self.assertIn("15.12.2026 Sonderkündigung nach Beitragserhöhung", out)
        self.assertIn("31.12.2026 Kündigung zum 31.03.2027", out)
        self.assertIn(f"10.01.2027 Dokument {rechnung.sha256[:8]}: Widerspruch gegen Beitrag", out)
        self.assertIn("Probleme im Aktenbaum", out)

    def test_overdue_document_deadline_comes_first(self):
        rows = {r["akte"]: r for r in self.json_of("akten", "list", "--json", "--stichtag", "2027-02-01")}
        h = rows[HAUSRAT]
        self.assertEqual(h["naechste_frist"]["datum"], "2027-01-10")
        self.assertTrue(h["dokument_fristen"][0]["ueberfaellig"])
        self.assertIn("(überfällig)", h["naechste_frist"]["was"])

    def test_new_creates_no_document_folder(self):
        code, out, err = self.cli("akten", "new", "versicherung/neu_beispiel", "--titel", "Neu")
        self.assertEqual(code, 0, err)
        folder = self.root.akte_dir("versicherung/neu_beispiel")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["akte.toml", "notizen.md"])
        self.assertIn("'papierkram dokumente intake <Datei> --akte versicherung/neu_beispiel'", out)
        self.assertEqual(self.cli("akten", "new", "versicherung/neu_beispiel")[0], 1)
        self.assertIn("Bereich", self.cli("akten", "new", "urlaub/x")[2])

    def test_missing_list(self):
        items = self.json_of("akten", "missing", "--json", "--stichtag", TODAY)
        self.assertEqual((items[0]["akte_key"], items[0]["what"], items[0]["priority"]), (STROM, "akte.toml fehlt", 100))
        hausrat = {i["what"]: i for i in items if i["akte_key"] == HAUSRAT}
        # one file of the old dokumente/ folder is not taken over yet: said first, with the command (M6)
        backlog = hausrat[f"1 Datei(en) liegen noch im Altbestand akten/{HAUSRAT}/dokumente/"]
        self.assertIn("'papierkram dokumente uebernehmen'", backlog["where"])
        self.assertIn("Altbestand", hausrat["Vertragsbedingungen (AVB/AGB)"]["where"])
        code, out, _ = self.cli("akten", "list", "--stichtag", TODAY)
        self.assertIn("1 Datei(en) noch im alten Ordner dokumente/, nicht gezählt", out)
        self.assertIn("noch nicht ins Archiv übernommen", out)
        self.assertEqual(hausrat["Vertragsbedingungen (AVB/AGB)"]["priority"], 50)
        self.assertIn(f"'papierkram dokumente intake <Datei> --akte {HAUSRAT}'", hausrat["Vertragsbedingungen (AVB/AGB)"]["where"])
        self.assertIn("Beitrag 2023, 2024, 2026", hausrat)
        self.assertEqual(hausrat["Beleg für den Beitrag 2026"]["priority"], 78)   # the 2025 invoice is too old
        missing_file = hausrat["Datei 2026-11-15_schreiben_beitragserhoehung.pdf"]
        self.assertEqual(missing_file["priority"], 40)
        self.assertIn(f"'papierkram dokumente akte <ref> {HAUSRAT}'", missing_file["where"])
        self.assertNotIn("Datei 2022-03-20_police_hausrat.pdf", hausrat)        # resolved by original name
        self.assertNotIn("Police / Vertrag", hausrat)                            # tag Police
        self.assertNotIn("Kündigungsfrist", hausrat)
        self.assertFalse(any(i["akte_key"] is None and "_unsortiert" in i["what"] for i in items))
        self.assertEqual([i["priority"] for i in items], sorted((i["priority"] for i in items), reverse=True))
        code, out, _ = self.cli("akten", "missing", "--akte", HAUSRAT, "--stichtag", TODAY)
        self.assertIn("wozu:", out)
        self.assertIn("wo:", out)
        self.assertNotIn(STROM, out)

    def test_missing_list_reads_the_tags(self):
        """vertrag counts as policy, bedingungen as terms, a dated recent invoice proves the premium; the
        document date counts, not the intake date"""
        police = self.docs["police"]
        self.store.rewrite(police, police.header.replace(tags=("vertrag",)))
        self.put(b"%PDF avb", slug="beispiel-avb", name="AVB.pdf", tags=("bedingungen",), akten=(HAUSRAT,))
        self.put(b"%PDF undatiert", slug="beispiel-undatiert", name="Rechnung.pdf", tags=("rechnung",), akten=(HAUSRAT,))
        whats = [i["what"] for i in self.json_of("akten", "missing", "--json", "--stichtag", TODAY, "--akte", HAUSRAT)]
        self.assertNotIn("Police / Vertrag", whats)
        self.assertNotIn("Vertragsbedingungen (AVB/AGB)", whats)
        self.assertIn("Beleg für den Beitrag 2026", whats)
        self.put(b"%PDF rechnung 2026", slug="beispiel-rechnung-2026", name="Rechnung_2026.pdf", tags=("Rechnung",),
                 akten=(HAUSRAT,), datum=dt.date(2026, 1, 5))
        whats = [i["what"] for i in self.json_of("akten", "missing", "--json", "--stichtag", TODAY, "--akte", HAUSRAT)]
        self.assertNotIn("Beleg für den Beitrag 2026", whats)


if __name__ == "__main__":
    unittest.main()
