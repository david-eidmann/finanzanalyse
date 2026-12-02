"""The chunk label in the index, the filters, the statistics, ChunkService and the commands
('dokumente bereich', 'liste/suche --bereich/--bereich-offen', 'zeige')."""
import datetime as dt
import json

from documents.archive.archive_case import ArchiveCase
from papierkram.documents.archive.archive_session import ArchiveSession
from papierkram.documents.archive.archive_statistics import ArchiveStatistics
from papierkram.documents.archive.chunk_error import ChunkError
from papierkram.documents.archive.chunk_service import ChunkService
from papierkram.documents.archive.paper_filter import PaperFilter
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.archive.tag_catalog import TagCatalog


class ChunkIndexTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.a = self.put(b"%PDF a", name="a.pdf", titel="Brief A", bereich="V1", bereich_text="Vogler Ordner",
                          scan_hinweis="Seite 2 fehlt",
                          herkunft=(Provenance.scan("Scan1.pdf", "1-2", dt.datetime(2026, 12, 1, 9)),))
        self.b = self.put(b"%PDF b", name="b.pdf", titel="Brief B", bereich="v1")
        self.c = self.put(b"%PDF c", name="c.pdf", titel="Brief C", bereich_offen=True)
        self.d = self.put(b"%PDF d", name="d.pdf", titel="Brief D")
        self.index().rebuild()

    def ids(self, **kw) -> set[str]:
        return set(self.repo.paper_ids(PaperFilter(**kw)))

    def test_index_columns_and_documents(self):
        rows = {r["sha256"]: tuple(r)[1:] for r in self.db.query(
            "SELECT sha256, chunk, chunk_text, chunk_open, scan_note FROM document")}
        self.assertEqual(rows[self.a.sha256], ("V1", "Vogler Ordner", 0, "Seite 2 fehlt"))
        self.assertEqual(rows[self.c.sha256], ("", "", 1, ""))
        doc = self.repo.find_sha(self.a.sha256)
        self.assertEqual((doc.chunk_label, doc.origins[0].seiten), ("V1 Vogler Ordner", "1-2"))
        self.assertIn("(Bereich V1 Vogler Ordner)", doc.line())
        self.assertEqual(doc.to_dict()["bereich"], "V1")
        self.assertIn("(Bereich offen)", self.repo.find_sha(self.c.sha256).line())

    def test_refresh_and_rebuild_give_the_same_tables(self):
        rebuilt = self.table_dump()
        self.db.execute("DELETE FROM document")
        self.db.execute("DELETE FROM document_fts")
        self.index().refresh(announce=False)
        self.assertEqual(self.table_dump(), rebuilt)

    def test_filters(self):
        self.assertEqual(self.ids(chunk=" V1 "), {self.a.sha256, self.b.sha256})
        self.assertEqual(self.ids(chunk="x9"), set())
        self.assertEqual(self.ids(chunk_open=True), {self.c.sha256})
        self.assertEqual(self.ids(origin=Provenance.SCAN), {self.a.sha256})

    def test_statistics(self):
        stats = ArchiveStatistics(self.repo, TagCatalog.load(self.ctx))
        facets = [(f.label, f.key, f.count) for f in stats.by_chunk()]
        self.assertEqual(facets, [("V1 Vogler Ordner", "V1", 2)])
        self.assertEqual(stats.open_chunks(), 1)
        self.assertIn(("Scan-Stapel", "scan", 1), [(f.label, f.key, f.count) for f in stats.by_origin()])


class ChunkServiceTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.doc = self.put(b"%PDF a", name="a.pdf", bereich_offen=True)
        self.index().rebuild()
        self.session = ArchiveSession(self.ctx)
        self.service = ChunkService(self.session)

    def test_complete_open_documents_and_keep_a_hand_edit(self):
        self.assertEqual([d.sha256 for d in self.service.open_documents()], [self.doc.sha256])
        path = self.doc.sidecar_path
        path.write_text(path.read_text(encoding="utf-8").replace("Text des Dokuments.", "Von Hand ergänzt."),
                        encoding="utf-8")
        after = self.service.set_chunk(self.doc, " V2 ", " Bank Ordner ")
        self.assertEqual((after.header.bereich, after.header.bereich_text, after.header.bereich_offen),
                         ("V2", "Bank Ordner", False))
        self.assertIn("Von Hand ergänzt.", after.text)
        self.assertEqual(self.service.open_documents(), [])
        self.assertEqual(self.db.query_one("SELECT chunk FROM document")["chunk"], "V2")
        again = self.service.set_chunk(after, "V2", "Bank Ordner")
        self.assertEqual(again.sidecar_sha256, after.sidecar_sha256)
        self.service.mark_open(after)
        self.assertEqual(len(self.service.open_documents()), 1)
        with self.assertRaises(ChunkError):
            self.service.set_chunk(after, "  ")


class ChunkCommandTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.a = self.put(b"%PDF a", name="a.pdf", titel="Stromrechnung", bereich_offen=True,
                          herkunft=(Provenance.scan("Scan1.pdf", "3-5,7", dt.datetime(2026, 12, 1, 9)),))
        self.b = self.put(b"%PDF b", name="b.pdf", titel="Wasserrechnung")

    def ok(self, *argv) -> str:
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def test_set_show_list_search_and_remove(self):
        ref = self.a.sha256[:8]
        self.assertIn("Bereich offen", self.ok("dokumente", "bereich", ref))
        out = self.ok("dokumente", "zeige", ref)
        self.assertIn("offen (Trennzettel noch nicht gescannt)", out)
        self.assertIn("Scan Scan1.pdf, Seiten 3-5,7 (gescannt 01.12.2026 09:00)", out)
        self.assertIn(self.a.sha256[:8], self.ok("dokumente", "liste", "--bereich-offen"))
        out = self.ok("dokumente", "bereich", ref, "V1", "Vogler", "Ordner")
        self.assertIn("jetzt Bereich V1 „Vogler Ordner“ (vorher Bereich offen)", out)
        self.assertEqual(self.store.find(self.a.sha256).header.bereich_text, "Vogler Ordner")
        listed = self.ok("dokumente", "liste", "--bereich", "v1")
        self.assertIn("Stromrechnung", listed)
        self.assertNotIn("Wasserrechnung", listed)
        self.assertIn("(Bereich V1 Vogler Ordner)", listed)
        data = json.loads(self.ok("dokumente", "liste", "--bereich", "V1", "--json"))
        self.assertEqual([(d["bereich"], d["bereich_text"], d["bereich_offen"]) for d in data],
                         [("V1", "Vogler Ordner", False)])
        self.assertIn("Stromrechnung", self.ok("dokumente", "suche", "Stromrechnung", "--bereich", "V1"))
        self.assertNotIn("Stromrechnung", self.ok("dokumente", "suche", "Wasserrechnung", "--bereich", "V1"))
        self.assertIn("nichts geändert", self.ok("dokumente", "bereich", ref, "V1", "Vogler Ordner"))
        self.assertIn("jetzt kein Bereich", self.ok("dokumente", "bereich", ref, "--kein"))
        self.assertIn("kein Dokument", self.ok("dokumente", "liste", "--bereich", "V1"))
        code, out, err = self.cli("dokumente", "bereich", ref, "V1", "--offen")
        self.assertEqual(code, 1)
        self.assertIn("--offen und --kein ohne Kürzel", out + err)
