"""ArchiveStatistics (aggregates per paper), ArchiveRepository.index_stamp and
DocumentStore.original_file. Invented data only."""
from documents.archive.paper_case import PaperCase
from documents.archive.test_tag_service import content
from finanzanalyse.documents.archive.archive_statistics import ArchiveStatistics
from finanzanalyse.documents.archive.archive_store_error import ArchiveStoreError
from finanzanalyse.documents.archive.archive_totals import ArchiveTotals
from finanzanalyse.documents.archive.paper_filter import PaperFilter
from finanzanalyse.documents.versions.sender_key import SenderKey


class ArchiveStatisticsTest(PaperCase):
    def setUp(self):
        super().setUp()
        self.stats = ArchiveStatistics(self.repo, self.catalog)

    @staticmethod
    def rows(facets):
        return [(f.label, f.key, f.count) for f in facets]

    def test_totals(self):
        self.assertEqual(self.stats.totals(), ArchiveTotals(papers=5, files=6, versions=1, pages=6, api_files=6,
                                                            local_files=0, input_tokens=7200, output_tokens=4800))

    def test_years_tags_senders(self):
        self.assertEqual(self.rows(self.stats.by_year()), [("2026", "2026", 3), ("2025", "2025", 1), ("2024", "2024", 1)])
        tags = {f.key: f for f in self.stats.by_tag()}
        self.assertEqual({k: f.count for k, f in tags.items()},
                         {"rechnung": 1, "mahnung": 1, "pflanzen": 1, "erledigt": 1, "firma": 1, "sonstiges": 1})
        self.assertEqual((tags["mahnung"].label, tags["mahnung"].description), ("mahnung", "Mahnung"))
        self.assertEqual((tags["sonstiges"].label, tags["sonstiges"].description), ("Sonstiges", ""))
        senders = self.stats.by_sender()
        self.assertEqual(self.rows(senders)[0], ("Beispielwerke AG", "beispielwerke", 2))
        self.assertEqual(len(senders), 3, "a paper without sender is left out")
        # the key of a facet is what the filter takes
        for facet in senders:
            self.assertEqual(len(self.repo.paper_ids(PaperFilter(sender_key=facet.key))), facet.count)
        self.assertEqual(SenderKey.of(senders[0].label), senders[0].key)

    def test_akten_and_origins(self):
        self.assertEqual(self.rows(self.stats.by_akte()), [("haus/strom", "haus/strom", 1), ("haus/zweit", "haus/zweit", 1)])
        self.assertEqual(self.stats.without_akte(), 4)
        self.assertEqual(self.rows(self.stats.by_origin()), [("Mail", "mail", 1), ("Datei/Ordner", "datei", 1),
                                                             ("Eingang", "eingang", 1), ("ohne Angabe", "ohne", 3)])
        for facet in self.stats.by_origin():
            self.assertEqual(len(self.repo.paper_ids(PaperFilter(origin=facet.key))), facet.count)

    def test_newest_by_intake(self):
        self.assertEqual(self.names(d.sha256 for d in self.stats.newest(3)), ["d", "c", "e"])

    def test_empty_archive(self):
        for sha in (self.a2, self.a, self.b, self.c, self.d, self.e):
            self.db.execute("DELETE FROM document WHERE sha256 = ?", (sha,))
        self.assertEqual(self.stats.totals(), ArchiveTotals(0, 0, 0, 0, 0, 0, 0, 0))
        self.assertEqual((self.stats.by_year(), self.stats.by_tag(), self.stats.by_sender(), self.stats.by_origin(),
                          self.stats.without_akte(), self.stats.newest()), ([], [], [], [], 0, []))


class IndexStampTest(PaperCase):
    def test_changes_with_the_index_only(self):
        first = self.repo.index_stamp()
        self.index().refresh(quiet=True)
        self.assertEqual(self.repo.index_stamp(), first, "a refresh that finds nothing new changes nothing")
        self.put(content(7), slug="neu", titel="Neu")
        self.index().refresh(quiet=True)
        second = self.repo.index_stamp()
        self.assertNotEqual(second, first)
        self.db.execute("DELETE FROM document WHERE sha256 = ?", (self.e,))
        self.assertNotEqual(self.repo.index_stamp(), second)


class OriginalFileTest(PaperCase):
    def test_the_original_inside_the_archive(self):
        doc = self.repo.find_sha(self.a)
        path = self.store.original_file(doc.path)
        self.assertEqual(path.read_bytes(), content(1))
        self.assertTrue(path.is_relative_to(self.ctx.data_dir.documents.resolve()))

    def test_refused(self):
        doc = self.repo.find_sha(self.a)
        sidecar = doc.path.rsplit(".", 1)[0] + ".md"
        (self.ctx.data_dir.root / "geheim.txt").write_text("erfunden", encoding="utf-8")
        for index_path in (sidecar, "dokumente/../geheim.txt", "../geheim.txt", "dokumente/2026/fehlt_12345678.pdf",
                           "dokumente", "dokumente/2026"):
            with self.subTest(index_path=index_path), self.assertRaises(ArchiveStoreError):
                self.store.original_file(index_path)
