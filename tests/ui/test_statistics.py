"""GET /api/statistik (invented archive, real server, temporary data dir): exact numbers, every filter of the numbers
lists exactly that many papers in /api/dokumente (number = list), the demo archive, the empty archive, the
'merkmal' parameter and its 400, /api/filter 'merkmale'."""
import datetime as dt
import unittest

from documents.archive.archive_case import header_for, info
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.archive.tag_catalog import TagCatalog
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_rules import ClassificationRules
from papierkram.documents.classification.classification_stamp import ClassificationStamp
from ui.data_case import DataCase
from ui.demo_archive import DemoArchive

DAY = dt.date(2026, 11, 20)
SCAN_NOTE = "Lesung unsicher auf Seite 2 (x); per Drittlesung geklärt: Seite 1 (y)"


class StatisticsCase(DataCase):
    """the helpers: GET /api/statistik, and the list behind a filter of the numbers"""

    def stats(self) -> dict:
        status, data = self.get("/api/statistik")
        self.assertEqual(status, 200, data)
        return data

    def listed(self, filter_: dict) -> int:
        status, data = self.get("/api/dokumente", groesse=100, **filter_)
        self.assertEqual(status, 200, (filter_, data))
        return data["gesamt"]

    def filters_of(self, stats: dict):
        """(label, anzahl, filter) of every number of /api/statistik that carries a filter"""
        for c in stats["kategorien"]:
            yield (c["titel"], c["anzahl"], c["filter"])
            for u in c["unter"]:
                yield (f"{c['titel']} / {u['titel']}", u["anzahl"], u["filter"])
        for m in stats["merkmale"]:
            for t in m["teile"]:
                yield (f"{m['merkmal']}:{t['teil']}", t["anzahl"], t["filter"])

    def assert_round_trip(self, stats: dict) -> int:
        n = 0
        for label, count, filter_ in self.filters_of(stats):
            if filter_ is None:
                continue
            with self.subTest(label):
                self.assertEqual(self.listed(filter_), count)
            n += 1
        return n


class SmallArchiveTest(StatisticsCase):
    def setUp(self):
        super().setUp()
        self.rules = ClassificationRules.from_file(DataDir.repo_root() / "regeln" / ClassificationRules.FILE_NAME)
        self.add(b"api", "Lohnbescheinigung", Classification(8, "steuer", "lohnsteuer"), "api")
        self.add(b"hand", "Bescheid", Classification(9, "steuer", "einkommensteuer"), "hand")
        self.add(b"plain", "Ohne Einstufung")
        self.add(b"local-text", "Textebene", transkription=info(quelle="lokal", modell="Textebene"))
        self.add(b"no-text", "Foto", transkription=info(quelle="lokal", modell="ohne Abschrift: Bild"))
        self.add(b"only-local", "Privat", Classification(2, "wohnen", "versorgung"), "api", nur_lokal=True)
        self.add(b"scan", "Scan", Classification(5, "wohnen", "versorgung"), "api",
                 herkunft=(Provenance.scan("Roh_1.pdf", "1-2"),), scan_hinweis=SCAN_NOTE)
        self.index().refresh()
        self.start_server(classification=lambda: self.rules)

    def add(self, content, title, classification=None, source=None, **header):
        header = header_for(content, datum=DAY, titel=title, absender="Beispiel AG", **header)
        if classification is not None and source == "api":
            header = ClassificationStamp.program(header, classification, "api", "modell-x", DAY)
        elif classification is not None:
            header = ClassificationStamp.hand(header, wichtigkeit=classification.wichtigkeit,
                                              kategorie=classification.kategorie,
                                              unterkategorie=classification.unterkategorie)
        return self.store.add(self.source(content, f"{title}.pdf"), header, f"Text {title}", title.lower().replace(" ", "-"))

    def segments(self, stats: dict, measure: str) -> dict:
        m = next(m for m in stats["merkmale"] if m["merkmal"] == measure)
        return {t["teil"]: t["anzahl"] for t in m["teile"]}

    def test_exact_numbers(self):
        stats = self.stats()
        self.assertEqual(stats["papiere"], 7)
        by_key = {c["schluessel"]: c for c in stats["kategorien"]}
        self.assertEqual({k: (c["anzahl"], c["wichtigkeit"]) for k, c in by_key.items()},
                         {"steuer": (2, 17), "wohnen": (2, 7), None: (3, 0)})
        self.assertIsNone(stats["kategorien"][-1]["schluessel"])
        self.assertEqual(sorted((u["schluessel"], u["anzahl"], u["wichtigkeit"]) for u in by_key["steuer"]["unter"]),
                         [("steuer/einkommensteuer", 1, 9), ("steuer/lohnsteuer", 1, 8)])
        self.assertEqual(by_key["wohnen"]["unter"][0]["anzahl"], 2)
        self.assertEqual(by_key["steuer"]["filter"], {"kategorie": "steuer"})
        self.assertEqual(by_key[None]["titel"], "ohne Einstufung")
        self.assertEqual(by_key[None]["filter"], {"merkmal": "einstufung:ohne"})
        self.assertEqual(stats["kategorie_abweichend"], 0)

    def test_quality_measures(self):
        stats = self.stats()
        self.assertEqual(self.segments(stats, "abschrift"), {"api": 5, "kopf": 0, "lokal": 1, "ohne": 1})
        self.assertEqual(self.segments(stats, "nur_lokal"), {"nein": 6, "ja": 1})
        self.assertEqual(self.segments(stats, "einstufung"), {"api": 3, "geschaetzt": 0, "hand": 1, "ohne": 3})
        self.assertEqual({k: v for k, v in self.segments(stats, "wichtigkeit").items() if v},
                         {"2": 1, "5": 1, "8": 1, "9": 1, "ohne": 3})
        scan = self.segments(stats, "scan")
        self.assertEqual({k: v for k, v in scan.items() if v}, {"lesung_unsicher": 1, "drittlesung": 1})
        self.assertEqual(scan["bereich_offen"], 0)
        by_measure = {m["merkmal"]: m for m in stats["merkmale"]}
        self.assertEqual(by_measure["scan"]["basis"], 1)
        for key in ("abschrift", "nur_lokal", "einstufung", "wichtigkeit"):
            with self.subTest(key):     # a partition: the segments add up to the base = all papers
                self.assertEqual(by_measure[key]["basis"], 7)
                self.assertEqual(sum(t["anzahl"] for t in by_measure[key]["teile"]), 7)

    def test_unclassified_paper_is_counted(self):
        none = next(c for c in self.stats()["kategorien"] if c["schluessel"] is None)
        self.assertGreaterEqual(none["anzahl"], 1)

    def test_every_filter_lists_what_the_number_says(self):
        self.assertGreater(self.assert_round_trip(self.stats()), 20)

    def test_merkmal_parameter_and_catalogue(self):
        status, data = self.get("/api/dokumente", merkmal="gibtsnicht:x")
        self.assertEqual(status, 400)
        self.assertIn("fehler", data)
        status, data = self.get("/api/dokumente", merkmal="abschrift:lokal", groesse=100)
        self.assertEqual([t["titel"] for t in data["treffer"]], ["Textebene"])
        status, data = self.get("/api/filter")
        by_value = {m["merkmal"]: m for m in data["merkmale"]}
        self.assertEqual(by_value["abschrift:ohne"]["anzahl"], 1)
        self.assertEqual(by_value["einstufung:hand"]["anzahl"], 1)
        self.assertEqual(by_value["abschrift:ohne"]["gruppe"], "Abschrift")


class EmptyArchiveTest(StatisticsCase):
    def test_empty_archive(self):
        self.index().refresh()
        self.start_server()
        stats = self.stats()
        self.assertEqual((stats["papiere"], stats["kategorien"], stats["seiten"]), (0, [], None))
        self.assertGreater(self.assert_round_trip(stats), 0)


class DemoStatisticsTest(StatisticsCase):
    def setUp(self):
        super().setUp()
        self.demo = DemoArchive(self.tmp / "demo" / "daten").build()
        rules = ClassificationRules.from_file(DataDir.repo_root() / "regeln" / ClassificationRules.FILE_NAME)
        catalog = TagCatalog.from_file(DataDir.repo_root() / "regeln" / TagCatalog.FILE_NAME)
        self.start_server(data_dir=DataDir(self.demo.data), catalog=lambda: catalog, classification=lambda: rules)

    def test_round_trip_on_the_demo_archive(self):
        stats = self.stats()
        self.assertGreaterEqual(stats["papiere"], 38)
        filters = {label: filter_ for label, _, filter_ in self.filters_of(stats)}
        self.assertIn("abschrift:kopf", filters)
        self.assertIn("ohne Einstufung", filters)
        self.assertTrue(any(f == {"kategorie": "steuer"} for f in filters.values()))
        self.assertGreater(self.assert_round_trip(stats), 20)
        none = next(c for c in stats["kategorien"] if c["schluessel"] is None)
        self.assertGreaterEqual(none["anzahl"], 5)
        self.assertEqual(sum(c["anzahl"] for c in stats["kategorien"]), stats["papiere"])
        local = next(t for m in stats["merkmale"] if m["merkmal"] == "nur_lokal" for t in m["teile"]
                     if t["teil"] == "ja")
        self.assertGreaterEqual(local["anzahl"], 2)


if __name__ == "__main__":
    unittest.main()


class ScanBalanceTest(unittest.TestCase):
    """the page balance of the overview is GroupingStatus' summary, the removed pages included: the classes add up"""

    def test_removed_pages_complete_the_balance(self):
        from types import SimpleNamespace
        from unittest import mock
        from papierkram.documents.scan.grouping.accounting_summary import AccountingSummary
        from papierkram.ui.scan_balance import ScanBalance
        summary = AccountingSummary(feeds=2, pages=12, documents=3, document_pages=6, empty=1, privacy=1,
                                    separators=1, duplicates=0, missing_pages=0, unclear=0, open_documents=0,
                                    problems=0, removed_documents=2, removed_pages=3)
        status = SimpleNamespace(summary=summary, plan=SimpleNamespace(origin=None, documents=[1]),
                                 accounting=SimpleNamespace(problems=[]))
        store = SimpleNamespace(feeds=lambda: ["erfunden"])
        with mock.patch("papierkram.ui.scan_balance.ScanStore", return_value=store), \
                mock.patch("papierkram.ui.scan_balance.GroupingStatus", return_value=status):
            data = ScanBalance(DataDir("unbenutzt")).to_dict()
        classes = ("in_dokumenten", "leer", "sichtschutz", "trenner", "dubletten", "unklar", "entfernt")
        self.assertEqual(data["seiten"], sum(data[k] for k in classes))
        self.assertEqual((data["entfernt"], data["entfernte_dokumente"], data["bilanz_stimmt"]), (3, 2, True))
