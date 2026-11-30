"""ArchiveIndex: refresh() gives the same tables as rebuild(), problems are reported, links survive."""
import datetime as dt
import hashlib
import io

from documents.archive.archive_case import ArchiveCase, full_header
from papierkram.cli.output import Output
from papierkram.documents.archive.sidecar import Sidecar
from papierkram.documents.repository import DocumentRepository

A = b"%PDF-1.4 erfundene Rechnung A"
B = b"%PDF-1.4 erfundener Bescheid B"
C = b"erfundene Notiz C"


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class ArchiveIndexTest(ArchiveCase):
    def fill(self):
        a = self.store.add(self.source(A), full_header(A), "Rechnung über Strom.\n", "beispiel-strom")
        b = self.put(B, slug="beispiel-bescheid", tags=("Gärtnerei", "gaertnerei", "amtliches"),
                     akten=("haus/beispiel_strom", "haus/beispiel_strom"), titel="Bescheid")
        c = self.put(C, slug="beispiel-notiz", name="notiz.txt")
        return a, b, c

    def assert_refresh_equals_rebuild(self):
        refreshed = self.index().refresh(quiet=True)
        after_refresh = self.table_dump()
        rebuilt = self.index().rebuild()
        self.assertEqual(after_refresh, self.table_dump())
        self.assertEqual(refreshed.documents, rebuilt.documents)
        self.assertEqual(sorted(refreshed.problems, key=repr), sorted(rebuilt.problems, key=repr))
        return rebuilt

    def kinds(self, report) -> list[str]:
        return sorted(p.kind for p in report.problems)

    def test_rebuild_reads_every_field(self):
        a, b, _ = self.fill()
        report = self.index().rebuild()
        self.assertEqual((report.documents, report.read, report.removed), (3, 3, 0))
        self.assertEqual(self.kinds(report), ["akte", "akte"])   # no contract haus/beispiel_strom
        doc = self.repo.find_sha(sha(A))
        self.assertEqual(doc.path, a.index_path)
        self.assertEqual((doc.document_date, doc.amount_cents, doc.due_date, doc.deadline, doc.pages, doc.local_only),
                         (dt.date(2026, 11, 14), 12345, dt.date(2026, 12, 1), dt.date(2026, 12, 15), 3, True))
        self.assertEqual(doc.tags, ("rechnung", "ausstehend", "haus"))
        self.assertEqual([r.wert for r in doc.references], ["K-000123", "R 42/2026"])
        other = self.repo.find_sha(sha(B))
        self.assertEqual((other.tags, other.tag_keys, other.akten),
                         (("Gärtnerei", "amtliches"), ("gaertnerei", "amtliches"), ("haus/beispiel_strom",)))

    def test_refresh_equals_rebuild_after_each_change(self):
        a, b, c = self.fill()
        self.index().refresh(quiet=True)
        self.assert_refresh_equals_rebuild()
        with self.subTest("add"):
            self.put(b"%PDF-1.4 vierte Datei", slug="beispiel-vier", tags=("haus",))
            self.assertEqual(self.index().refresh(quiet=True).read, 1)
            self.assert_refresh_equals_rebuild()
        with self.subTest("hand edit"):
            text = a.sidecar_path.read_text(encoding="utf-8")
            a.sidecar_path.write_bytes(text.replace('titel = "Jahresabrechnung Strom 2026"',
                                                    'titel = "Von Hand geändert"').encode())
            self.assertEqual(self.index().refresh(quiet=True).read, 1)
            self.assertEqual(self.repo.find_sha(sha(A)).title, "Von Hand geändert")
            self.assert_refresh_equals_rebuild()
        with self.subTest("changed tags"):
            Sidecar(b.header.replace(tags=("verein",)), b.text).write(b.sidecar_path)
            self.index().refresh(quiet=True)
            self.assertEqual(self.repo.find_sha(sha(B)).tag_keys, ("verein",))
            self.assert_refresh_equals_rebuild()
        with self.subTest("sidecar deleted"):
            c.sidecar_path.unlink()
            report = self.index().refresh(quiet=True)
            self.assertEqual(report.removed, 1)
            self.assertIsNone(self.repo.find_sha(sha(C)))
            self.assertIn("ohne_begleitdatei", self.kinds(report))
            self.assert_refresh_equals_rebuild()
        with self.subTest("broken sidecar"):
            a.sidecar_path.write_bytes(b"+++\nid = 1\n+++\n\n")
            report = self.index().refresh(quiet=True)
            self.assertIsNone(self.repo.find_sha(sha(A)))
            self.assertIn("begleitdatei", self.kinds(report))
            self.assert_refresh_equals_rebuild()

    def test_problems_are_reported_and_left_out(self):
        a, b, c = self.fill()
        year = self.ctx.data_dir.documents / "2026"
        # sidecar without original
        lonely = year / f"2026-01-02_ohne-original_{'1' * 8}.md"
        lonely.write_bytes(b.sidecar_path.read_bytes())
        # original without sidecar
        (year / f"2026-01-03_ohne-md_{'2' * 8}.pdf").write_bytes(b"x")
        # id differs from the hash in the name
        wrong = year / f"2026-01-04_falsche-id_{'3' * 8}.pdf"
        wrong.write_bytes(B)
        wrong.with_suffix(".md").write_bytes(b.sidecar_path.read_bytes())
        # second sidecar with the same id (same hash8, other slug): the first in name order wins
        dup = year / f"2026-11-30_zweite-kopie_{sha(C)[:8]}.txt"
        dup.write_bytes(C)
        dup.with_suffix(".md").write_bytes(c.sidecar_path.read_bytes())
        # badly named file
        (year / "Scan 0001.pdf").write_bytes(b"y")
        report = self.index().rebuild()
        self.assertEqual(self.kinds(report), ["akte", "akte", "doppelt", "kennung", "name",
                                              "ohne_begleitdatei", "ohne_original"])
        self.assertEqual(report.documents, 3)
        self.assertEqual(self.repo.find_sha(sha(C)).path, c.index_path)
        self.assert_refresh_equals_rebuild()
        # the first copy goes: the second one takes over (in both operations)
        c.sidecar_path.unlink()
        refreshed = self.assert_refresh_equals_rebuild()
        self.assertEqual(self.repo.find_sha(sha(C)).file_name, dup.name)
        self.assertNotIn("doppelt", self.kinds(refreshed))
        # the earlier name comes back: it wins again, the indexed later copy becomes the duplicate
        Sidecar(c.header, c.text).write(c.sidecar_path)
        refreshed = self.assert_refresh_equals_rebuild()
        self.assertEqual(self.repo.find_sha(sha(C)).path, c.index_path)
        self.assertIn("doppelt", self.kinds(refreshed))

    def test_link_repository_finds_archived_paths_by_sha(self):
        """DocumentRepository (link table) resolves a content hash to the archive index path"""
        a, _, _ = self.fill()
        self.index().refresh(quiet=True)
        self.assertEqual(DocumentRepository(self.db).find_sha(sha(A)), [a.index_path])
        self.assertEqual(DocumentRepository(self.db).find_sha("0" * 64), [])

    def test_unknown_akte_is_reported_known_is_not(self):
        self.fill()
        self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('haus/beispiel_strom', 'haus', 'Strom')")
        self.assertEqual(self.kinds(self.index().rebuild()), [])

    def test_pruefen_detects_a_changed_original(self):
        a, _, _ = self.fill()
        self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('haus/beispiel_strom', 'haus', 'Strom')")
        a.original_path.write_bytes(A.replace(b"A", b"X"))     # same size, other content
        self.assertEqual(self.kinds(self.index().rebuild()), [])
        report = self.index().rebuild(check_originals=True)
        self.assertEqual([(p.kind, p.path) for p in report.problems], [("inhalt", a.index_path)])
        self.assertIsNotNone(self.repo.find_sha(sha(A)), "a changed original stays indexed, it is only reported")

    def test_link_survives_and_is_repointed_by_sha(self):
        a, _, _ = self.fill()
        t = self.booking()
        old = "akten/haus/beispiel_strom/dokumente/2026-11-14_rechnung_strom.pdf"
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (old, sha(A), t))
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES ('akten/weg.pdf', ?, ?, 'manual')", ("9" * 64, t))
        report = self.index().rebuild()
        self.assertEqual(report.links_reattached, 1)
        self.assertEqual([(p.kind, p.path) for p in report.problems if p.kind == "verknuepfung"],
                         [("verknuepfung", "akten/weg.pdf")])
        self.assertEqual(self.db.query_one("SELECT document_path FROM document_link WHERE document_sha256 = ?",
                                           (sha(A),))[0], a.index_path)
        self.index().rebuild()
        self.assertEqual(self.db.query_one("SELECT count(*) FROM document_link")[0], 2, "links are never deleted")
        self.assert_refresh_equals_rebuild()

    def test_refresh_warns_once_unless_quiet(self):
        self.fill()
        self.index().refresh(quiet=True)
        self.assertEqual(self.out.getvalue(), "")
        self.index().refresh()
        self.assertEqual(self.out.getvalue().count("Achtung"), 1)
        self.assertIn("2 weitere(s) Problem(e)", self.out.getvalue())

    def test_every_file_kept_out_of_the_index_is_named_also_with_json(self):
        c = self.put(C, slug="beispiel-notiz", name="notiz.txt")
        year = self.ctx.data_dir.documents / "2026"
        lonely = year / f"2026-01-02_ohne-original_{'1' * 8}.md"
        lonely.write_bytes(c.sidecar_path.read_bytes())
        bare = year / f"2026-01-03_ohne-md_{'2' * 8}.pdf"
        bare.write_bytes(b"x")
        wrong = year / f"2026-01-04_falsche-id_{'3' * 8}.txt"
        wrong.write_bytes(C)
        wrong.with_suffix(".md").write_bytes(c.sidecar_path.read_bytes())
        dup = year / f"2026-11-30_zweite-kopie_{sha(C)[:8]}.txt"
        dup.write_bytes(C)
        dup.with_suffix(".md").write_bytes(c.sidecar_path.read_bytes())
        scan = year / "Scan 0001.pdf"
        scan.write_bytes(b"y")
        out, err = io.StringIO(), io.StringIO()
        self.ctx.output = Output(out, err)
        self.index().refresh()
        self.index().refresh(quiet=True)
        for path in (lonely, bare, wrong, dup.with_suffix(".md"), scan):
            line = f"{self.store.index_path(path)} fehlt in Liste, Suche und Fristen"
            self.assertIn(line, out.getvalue())
            self.assertIn(line, err.getvalue())
        self.assertNotIn("weitere(s) Problem(e)", out.getvalue())

    def test_empty_store(self):
        report = self.index().refresh()
        self.assertEqual((report.documents, report.problems), (0, []))
        self.assertEqual(self.repo.all(), [])
