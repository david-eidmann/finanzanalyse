"""A sidecar the index cannot take (unreadable, an integer beyond 64 bit, a refused row) is a named
problem of that one file - never a crash, never silent: listing commands name it, 'zeige' finds it by
hash, 'reindex --pruefen' fails. Storing one document indexes just that one. Invented data only."""
import json
from unittest import mock

from documents.archive.archive_case import ArchiveCase
from documents.archive.test_tag_service import content
from finanzanalyse.documents.archive.archive_index_tables import ArchiveIndexTables


class IndexSafetyTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.docs = [self.put(content(i), slug=f"doc-{i}", titel=f"Titel {i}") for i in range(3)]
        self.bad = self.docs[1]
        self.text = self.bad.sidecar_path.read_text("utf-8")

    def edit(self, old, new):
        self.bad.sidecar_path.write_text(self.text.replace(old, new), "utf-8", newline="\n")

    def test_integer_beyond_64_bit_is_a_problem_of_that_file(self):
        self.edit("akten = []", "akten = []\nbetrag_cent = 99999999999999999999")
        report = self.index().refresh(quiet=True)
        self.assertEqual(report.documents, 2)
        [problem] = report.problems
        self.assertEqual(problem.kind, "begleitdatei")
        self.assertIn("betrag_cent", problem.text)
        self.assertIn(self.bad.sidecar_path.name, problem.text)
        code, out, _ = self.finanz("dokumente", "liste")
        self.assertEqual(code, 0)
        self.assertIn(self.bad.sidecar_path.name, out)

    def test_a_row_the_index_refuses_drops_only_that_document(self):
        original = ArchiveIndexTables.insert

        def refuse(tables, doc, size):
            if doc.sha256 == self.bad.sha256:
                raise OverflowError("Python int too large to convert to SQLite INTEGER")
            return original(tables, doc, size)

        with mock.patch.object(ArchiveIndexTables, "insert", refuse):
            report = self.index().rebuild()
        self.assertEqual(report.documents, 2)
        self.assertEqual([(p.kind, p.path) for p in report.problems], [("index", self.bad.index_path)])
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document_fts")["n"], 2)

    def test_unreadable_sidecar_is_named_by_every_listing_and_found_by_hash(self):
        self.edit('titel = "Titel 1"', 'titel = 1')
        name = self.bad.sidecar_path.name
        for argv in (("liste",), ("fristen",), ("suche", "Titel")):
            code, out, err = self.finanz("dokumente", *argv)
            self.assertIn(name, out, argv)
            self.assertIn("'titel'", out, argv)
        code, out, err = self.finanz("dokumente", "fristen", "--json")
        self.assertEqual(json.loads(out), [])
        self.assertIn(name, err, "machine-readable output: named on stderr")
        for ref in (self.bad.sha256[:6], self.bad.sha256[:20], name):
            code, out, err = self.finanz("dokumente", "zeige", ref)
            self.assertNotEqual(code, 0)
            self.assertIn(self.bad.index_path.rsplit(".", 1)[0], err, ref)
            self.assertIn("reparieren", err, ref)
        code, _, _ = self.finanz("dokumente", "reindex", "--pruefen")
        self.assertEqual(code, 1)

    def test_leftover_temp_file_is_reported_by_reindex(self):
        (self.bad.original_path.parent / "temp_2026-11-29_x_00000000.pdf").write_bytes(b"halb")
        report = self.index().rebuild()
        self.assertEqual([p.kind for p in report.problems], ["zwischendatei"])
        self.assertEqual(self.index().refresh(quiet=True).problems, [], "refresh stays quiet about it")


class IndexOneDocumentTest(ArchiveCase):
    def test_index_document_equals_refresh(self):
        self.index().refresh(quiet=True)
        doc = self.put(content(7), titel="Neu", tags=("haus",))
        report = self.index().index_document(doc)
        self.assertEqual((report.read, report.documents, report.problems), (1, 1, []))
        self.assertEqual(self.repo.get(doc.sha256[:8]).title, "Neu")
        indexed = self.table_dump()
        self.assertEqual(self.index().refresh(quiet=True).read, 0, "nothing left to pick up")
        self.index().rebuild()
        self.assertEqual(indexed, self.table_dump())
        again = self.store.rewrite(doc, doc.header.replace(titel="Geändert"))
        self.index().index_document(again)
        self.assertEqual(self.repo.get(doc.sha256[:8]).title, "Geändert")
        self.assertEqual(self.index().refresh(quiet=True).read, 0)
