"""The data routes against a small invented archive: overview, filter, search/list (each filter, combined,
paging, sorts, versions collapsed, snippets), one document, deadlines equal to the CLI, bad parameters, and
that no route reads every transcript."""
import datetime as dt
import json
import unittest
from unittest import mock

from finanzanalyse.documents.archive.archive_repository import ArchiveRepository
from finanzanalyse.documents.versions.sender_key import SenderKey
from ui.data_case import SCRIPT_TEXT, DataCase
from ui.ui_case import TODAY


class DataRoutesTest(DataCase):
    def setUp(self):
        super().setUp()
        self.build()
        self.start_server()

    # --- /api/uebersicht ------------------------------------------------------------------------------
    def test_overview_numbers(self):
        status, data = self.get("/api/uebersicht")
        self.assertEqual(status, 200)
        z = data["zahlen"]
        self.assertEqual((z["papiere"], z["dateien"], z["fassungen"]), (6, 7, 1))
        self.assertEqual(z["seiten"], 2)
        # open: strom faellig 01.12. and the overdue frist of its scan, the letter's to-do; overdue: the frist
        self.assertEqual((z["offen"], z["ueberfaellig"]), (3, 1))
        self.assertEqual(data["nach_jahr"][0], {"jahr": 2026, "anzahl": 4})
        self.assertIn({"jahr": 2024, "anzahl": 1}, data["nach_jahr"])
        rechnung = next(t for t in data["nach_tag"] if t["key"] == "rechnung")
        self.assertEqual((rechnung["anzahl"], rechnung["beschreibung"]), (2, "Rechnung"))
        werke = data["nach_absender"][0]
        self.assertEqual((werke["absender"], werke["anzahl"]), ("Beispielwerke GmbH", 2), "two spellings, one key")
        self.assertEqual(data["absender_gesamt"], 4)
        self.assertEqual(data["nach_akte"], [{"akte": "haus/strom", "anzahl": 1}])
        self.assertEqual(data["ohne_akte"], 5)
        origins = {o["art"]: (o["titel"], o["anzahl"]) for o in data["nach_herkunft"]}
        self.assertEqual(origins, {"mail": ("Mail", 1), "datei": ("Datei/Ordner", 1), "eingang": ("Eingang", 1),
                                   "ohne": ("ohne Angabe", 3)})
        self.assertEqual(data["neueste"][0]["id"], self.undated.sha256)
        self.assertEqual(len(data["neueste"]), 6)
        self.assertEqual(data["zu_tun_gesamt"], 3)
        self.assertTrue(data["zu_tun"][0]["ueberfaellig"])
        self.assertEqual(data["zu_tun"][0]["id"], self.strom_scan.sha256)
        self.assertEqual(data["zu_tun"][0]["papier"], self.strom.sha256)
        k = data["kosten"]
        self.assertEqual((k["api_dateien"], k["lokal_dateien"]), (7, 0))
        self.assertEqual(k["input_tokens"], 7 * 1200)
        self.assertRegex(k["usd"], r"^\d+\.\d\d$")
        self.assertTrue(k["hinweis"])

    def test_paper_short_form(self):
        _, data = self.get("/api/dokumente")
        strom = next(t for t in data["treffer"] if t["id"] == self.strom.sha256)
        self.assertEqual(strom["datum"], "2026-11-14")
        self.assertEqual(strom["eingang"], "2026-11-20")
        self.assertEqual(strom["tags"], ["rechnung", "ausstehend"])
        self.assertEqual(strom["akten"], ["haus/strom"])
        self.assertEqual((strom["betrag_cent"], strom["betrag"]), (12345, "123,45 €"))
        self.assertEqual((strom["endung"], strom["seiten"]), ("pdf", 2))
        self.assertEqual((strom["anzahl_fassungen"], strom["ist_fassung"], strom["hauptdokument"]), (1, False, None))
        self.assertEqual(strom["herkunft"], ["eingang"])
        self.assertEqual((strom["status"], strom["naechste_frist"]), ("ueberfaellig", "2026-11-25"))
        self.assertIsNone(strom["ausschnitt"])
        undated = next(t for t in data["treffer"] if t["id"] == self.undated.sha256)
        self.assertEqual((undated["datum"], undated["status"], undated["herkunft"], undated["endung"]),
                         (None, None, [], "txt"))
        letter = next(t for t in data["treffer"] if t["id"] == self.letter.sha256)
        self.assertEqual((letter["status"], letter["handlungsbedarf"]), ("offen", "Formular zurückschicken"))
        done = next(t for t in data["treffer"] if t["id"] == self.done.sha256)
        self.assertEqual(done["status"], "erledigt")

    # --- /api/filter ----------------------------------------------------------------------------------
    def test_filter_choices_are_complete(self):
        status, data = self.get("/api/filter")
        self.assertEqual(status, 200)
        self.assertEqual({t["key"] for t in data["tags"]},
                         {"rechnung", "ausstehend", "pflanzen", "firma", "mahnung", "erledigt", "versicherung"})
        self.assertEqual(data["akten"], [{"akte": "haus/strom", "anzahl": 1}])
        self.assertEqual(len(data["absender"]), 4)
        self.assertEqual([j["jahr"] for j in data["jahre"]], [2026, 2025, 2024])
        self.assertEqual({h["art"] for h in data["herkunft"]}, {"mail", "datei", "eingang", "ohne"})

    # --- /api/dokumente -------------------------------------------------------------------------------
    def test_list_without_parameters_newest_paper_date_first(self):
        _, data = self.get("/api/dokumente")
        self.assertEqual((data["gesamt"], data["seite"], data["seiten"], data["groesse"]), (6, 1, 1, 25))
        self.assertEqual(data["sort"], "datum_ab")
        self.assertIsNone(data["suche"])
        self.assertEqual(self.ids(data), [self.undated.sha256, self.strom.sha256, self.done.sha256,
                                          self.image.sha256, self.plants.sha256, self.letter.sha256])

    def test_sorts(self):
        _, asc = self.get("/api/dokumente", sort="datum_auf")
        self.assertEqual(self.ids(asc)[0], self.letter.sha256)
        self.assertEqual(asc["sort"], "datum_auf")
        _, received = self.get("/api/dokumente", sort="eingang_ab")
        self.assertEqual(self.ids(received)[:2], [self.undated.sha256, self.strom.sha256])
        _, relevance = self.get("/api/dokumente", sort="relevanz")
        self.assertEqual(relevance["sort"], "datum_ab", "without text relevance falls back")
        _, searched = self.get("/api/dokumente", q="Rechnung")
        self.assertEqual(searched["sort"], "relevanz")
        _, searched_by_date = self.get("/api/dokumente", q="Rechnung", sort="datum_auf")
        self.assertEqual(searched_by_date["sort"], "datum_auf")
        dates = [t["datum"] for t in searched_by_date["treffer"]]
        self.assertEqual(dates, sorted(dates))

    def test_each_filter_alone(self):
        werke = SenderKey.of("Beispielwerke GmbH")
        cases = {
            (("tag", "rechnung"),): [self.strom, self.plants],
            (("tag", "ausstehend"),): [self.strom],                       # a tag of the version finds the paper
            (("akte", "haus/strom"),): [self.strom],
            (("absender", werke),): [self.strom, self.done],
            (("jahr", "2025"),): [self.plants],
            (("von", "2026-01-01"),): [self.strom, self.done, self.image, self.undated],
            (("bis", "2025-12-31"),): [self.plants, self.letter],
            (("herkunft", "mail"),): [self.plants],
            (("herkunft", "datei"),): [self.letter],
            (("herkunft", "eingang"),): [self.strom],
            (("herkunft", "ohne"),): [self.done, self.undated, self.image],
            (("frist", "1"),): [self.strom, self.done],
            (("zu_tun", "1"),): [self.letter],
            (("status", "offen"),): [self.strom, self.letter],
            (("status", "ueberfaellig"),): [self.strom],
            (("status", "erledigt"),): [self.done],
            (("q", "Topf"),): [self.plants],
        }
        for params, expected in cases.items():
            with self.subTest(params):
                status, data = self.get("/api/dokumente", **dict(params))
                self.assertEqual(status, 200, data)
                self.assertEqual(set(self.ids(data)), {d.sha256 for d in expected})
                self.assertEqual(data["gesamt"], len(expected))

    def test_combined_filters(self):
        _, data = self.get("/api/dokumente", tag="rechnung", jahr="2026")
        self.assertEqual(self.ids(data), [self.strom.sha256])
        _, data = self.get("/api/dokumente", tag=["rechnung", "pflanzen"])
        self.assertEqual(self.ids(data), [self.plants.sha256])
        _, data = self.get("/api/dokumente", q="Rechnung", herkunft="mail")
        self.assertEqual(self.ids(data), [self.plants.sha256])
        _, data = self.get("/api/dokumente", jahr="2026", von="2026-11-01", status="offen")
        self.assertEqual(self.ids(data), [self.strom.sha256])
        _, data = self.get("/api/dokumente", jahr="2024", tag="rechnung")
        self.assertEqual(data["gesamt"], 0)

    def test_tag_includes_what_it_umfasst(self):
        _, data = self.get("/api/dokumente", tag="arbeit")
        self.assertEqual(set(self.ids(data)), {self.plants.sha256, self.letter.sha256})

    def test_versions_collapsed_and_found_in_version(self):
        _, data = self.get("/api/dokumente", q="Eingangsstempel")
        self.assertEqual(self.ids(data), [self.strom.sha256])
        hit = data["treffer"][0]
        self.assertEqual(hit["gefunden_in_fassung"], self.strom_scan.sha256)
        self.assertEqual(hit["anzahl_fassungen"], 1)
        self.assertEqual(data["suche"]["stufe"], 1)
        self.assertTrue(data["suche"]["stufe_text"])
        self.assertEqual(data["suche"]["versucht"], [1])
        _, both = self.get("/api/dokumente", q="Zählerstand")
        self.assertEqual(self.ids(both), [self.strom.sha256], "main and version match: the paper once")

    def test_snippet_parts(self):
        _, data = self.get("/api/dokumente", q="Topf")
        parts = data["treffer"][0]["ausschnitt"]
        self.assertEqual("".join(p["text"] for p in parts).strip(), "Rechnung Pflanzen Topf Erde")
        self.assertEqual([p["text"] for p in parts if p["treffer"]], ["Topf"])
        self.assertTrue(all(set(p) == {"text", "treffer"} for p in parts))

    def test_tag_filter_notes_with_text(self):
        _, data = self.get("/api/dokumente", q="Rechnung", tag="arbeit")
        self.assertIn("arbeit (mit gärtnerei, pflanzen, firma)", data["suche"]["filter"])

    def test_paging(self):
        for n in range(20):
            self.put(f"erfundene Seite {n}".encode(), slug=f"seite-{n}", name=f"S{n}.pdf",
                     datum=dt.date(2023, 1, 1) + dt.timedelta(days=n), titel=f"Blatt {n}")
        self.index().refresh()
        seen = []
        for page in (1, 2, 3):
            _, data = self.get("/api/dokumente", groesse="10", seite=str(page))
            self.assertEqual((data["gesamt"], data["seiten"], data["seite"], data["groesse"]), (26, 3, page, 10))
            seen += self.ids(data)
        self.assertEqual(len(seen), 26)
        self.assertEqual(len(set(seen)), 26)
        _, beyond = self.get("/api/dokumente", groesse="10", seite="4")
        self.assertEqual(beyond["treffer"], [])

    def test_bad_parameters_are_400(self):
        bad = [{"unbekannt": "1"}, {"groesse": "5"}, {"groesse": "101"}, {"seite": "0"}, {"seite": "x"},
               {"jahr": "zwei"}, {"jahr": "1800"}, {"von": "01.01.2026"}, {"bis": "2026-13-01"},
               {"von": "2026-02-01", "bis": "2026-01-01"}, {"jahr": "2026", "bis": "2025-01-01"},
               {"herkunft": "post"}, {"status": "irgendwie"}, {"sort": "titel"}, {"frist": "ja"},
               {"zu_tun": "2"}, {"tag": "!!!"}, {"q": ["a", "b"]}, {"akte": ["a", "b"]}]
        for params in bad:
            with self.subTest(params):
                status, data = self.get("/api/dokumente", **params)
                self.assertEqual(status, 400, data)
                self.assertTrue(data["fehler"])

    # --- /api/dokument/<id> ---------------------------------------------------------------------------
    def test_document_main(self):
        status, data = self.get(f"/api/dokument/{self.strom.sha256}")
        self.assertEqual(status, 200)
        d = data["dokument"]
        self.assertEqual((d["id"], d["original"], d["original_url"]),
                         (self.strom.sha256, "Strom.pdf", f"/original/{self.strom.sha256}"))
        self.assertEqual((d["betrag"], d["endung"], d["mime"]), ("123,45 €", "pdf", "application/pdf"))
        self.assertEqual(d["herkunft_zeilen"], ["Eingang Scan_0001.pdf"])
        self.assertEqual([(e["art"], e["status"]) for e in d["eintraege"]], [("faellig", "offen")])
        self.assertEqual(d["transkription"], {"quelle": "api", "modell": "claude-sonnet-5-5", "datum": "2026-11-29",
                                              "input_tokens": 1200, "output_tokens": 800})
        self.assertEqual(d["referenzen"], [{"art": "Kundennummer", "wert": "K-000123"}])
        self.assertIsNone(data["papier"]["hauptdokument"])
        self.assertEqual([p["id"] for p in data["papier"]["fassungen"]], [self.strom_scan.sha256])
        self.assertIsNone(data["papier"]["fassung_hinweis"])
        self.assertEqual(data["getrennt_von"], [])
        self.assertEqual(data["verknuepfungen"], [])
        self.assertIn("| A | B |", data["text"])
        self.assertIn("<!-- Seite 1 -->", data["text"])

    def test_document_version(self):
        _, data = self.get(f"/api/dokument/{self.strom_scan.sha256}")
        self.assertEqual(data["dokument"]["hauptdokument"], self.strom.sha256)
        self.assertEqual(data["papier"]["hauptdokument"]["id"], self.strom.sha256)
        self.assertEqual(data["papier"]["fassungen"], [])
        self.assertEqual([(e["art"], e["status"]) for e in data["dokument"]["eintraege"]], [("frist", "überfällig")])

    def test_document_with_mail_origin_and_image(self):
        _, data = self.get(f"/api/dokument/{self.plants.sha256}")
        self.assertEqual(data["dokument"]["herkunft_zeilen"],
                         ["Mail vom 11.03.2025 von shop@gaertnerbedarf.example „Ihre Rechnung“, Anhang Rechnung.pdf"])
        _, image = self.get(f"/api/dokument/{self.image.sha256}")
        self.assertEqual((image["dokument"]["endung"], image["dokument"]["mime"]), ("png", "image/png"))

    def test_script_in_a_transcript_arrives_as_plain_json_text(self):
        status, headers, body = self.request(f"/api/dokument/{self.letter.sha256}")
        self.assertEqual(status, 200)
        self.assertEqual(self.header(headers, "Content-Type"), "application/json; charset=utf-8")
        self.assertEqual(self.header(headers, "X-Content-Type-Options"), "nosniff")
        self.assertEqual(json.loads(body)["text"].strip(), SCRIPT_TEXT)

    def test_unknown_document_is_404(self):
        status, data = self.get("/api/dokument/" + "0" * 64)
        self.assertEqual(status, 404)
        self.assertIn("Kein Dokument", data["fehler"])
        self.assertEqual(self.get(f"/api/dokument/{self.strom.sha256[:8]}")[0], 404)
        self.assertEqual(self.get(f"/api/dokument/{self.strom.sha256}", x="1")[0], 400)

    # --- /api/fristen ---------------------------------------------------------------------------------
    def test_deadlines_equal_the_cli(self):
        for args, params in ((["--stichtag", "2026-11-29"], {}), (["--alle", "--stichtag", "2026-11-29"], {"alle": "1"}),
                             (["--stichtag", "2026-11-26"], {"stichtag": "2026-11-26"})):
            with self.subTest(args):
                code, out, err = self.finanz("dokumente", "fristen", "--json", *args)
                self.assertEqual(code, 0, err)
                cli = [(e["id"], e["art"], e["datum"], e["text"], e["status"], e["ueberfaellig"])
                       for e in json.loads(out)]
                _, data = self.get("/api/fristen", **params)
                ours = [(e["id"], e["art"], e["datum"], e["text"], e["status"], e["ueberfaellig"])
                        for e in data["eintraege"]]
                self.assertEqual(ours, cli)
                self.assertEqual(data["zahlen"]["gesamt"], len(cli))
        _, data = self.get("/api/fristen", alle="1")
        self.assertEqual(data["stichtag"], TODAY.isoformat())
        self.assertIn("erledigt", [e["status"] for e in data["eintraege"]])
        scan_entry = next(e for e in data["eintraege"] if e["id"] == self.strom_scan.sha256)
        self.assertEqual((scan_entry["papier"], scan_entry["hauptdokument"], scan_entry["art_text"]),
                         (self.strom.sha256, self.strom.sha256, "Frist"))
        self.assertEqual(scan_entry["fassungen_hinweis"], f"(Fassung von {self.strom.sha256[:8]})")
        self.assertEqual(data["zahlen"], {"offen": 3, "ueberfaellig": 1, "gesamt": 4})

    def test_deadlines_bad_parameters(self):
        for params in ({"alle": "ja"}, {"stichtag": "morgen"}, {"x": "1"}):
            self.assertEqual(self.get("/api/fristen", **params)[0], 400, params)

    # --- transcripts ----------------------------------------------------------------------------------
    def test_no_route_reads_every_transcript(self):
        real = ArchiveRepository.transcripts
        calls = []

        def transcripts(repo, shas=None):
            calls.append(None if shas is None else list(shas))
            return real(repo, shas)
        with mock.patch.object(ArchiveRepository, "transcripts", transcripts), \
                mock.patch.object(ArchiveRepository, "all", side_effect=AssertionError("all loaded")), \
                mock.patch.object(ArchiveRepository, "papers", side_effect=AssertionError("papers loaded")):
            for path, params in (("/api/uebersicht", {}), ("/api/filter", {}), ("/api/dokumente", {}),
                                 ("/api/dokumente", {"q": "Rechnung"}), ("/api/dokumente", {"status": "offen"}),
                                 ("/api/fristen", {"alle": "1"}), (f"/api/dokument/{self.strom.sha256}", {}),
                                 ("/api/dubletten", {}), ("/api/nicht_aufgenommen", {}), ("/api/app", {})):
                with self.subTest(path, **params):
                    self.assertEqual(self.get(path, **params)[0], 200)
        self.assertNotIn(None, calls)
        self.assertTrue(all(len(c) <= 1 for c in calls), calls)


if __name__ == "__main__":
    unittest.main()
