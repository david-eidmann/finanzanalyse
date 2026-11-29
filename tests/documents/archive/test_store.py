import datetime as dt
import hashlib
import unittest

from documents.archive.archive_case import ArchiveCase, header_for
from finanzanalyse.core.atomic_writer import AtomicWriter
from finanzanalyse.documents.archive.archive_store_error import ArchiveStoreError
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.archive.stored_name import StoredName

CONTENT = b"%PDF-1.4 erfundene Rechnung"
SHA = hashlib.sha256(CONTENT).hexdigest()


class StoredNameTest(unittest.TestCase):
    def test_build_and_parse(self):
        name = StoredName.build(dt.date(2026, 11, 14), "beispiel-rechnung", SHA, ".PDF")
        self.assertEqual(name.file_name, f"2026-11-14_beispiel-rechnung_{SHA[:8]}.pdf")
        self.assertEqual(name.sidecar_name, f"2026-11-14_beispiel-rechnung_{SHA[:8]}.md")
        self.assertEqual(StoredName.parse(name.file_name), name)
        self.assertIsNone(StoredName.parse("Scan 0001.pdf"))
        self.assertIsNone(StoredName.parse("2026-02-30_x_abcdef12.pdf"))

    def test_md_original_and_bad_slug_are_refused(self):
        with self.assertRaises(ArchiveStoreError):
            StoredName.build(dt.date(2026, 1, 1), "notiz", SHA, ".md")
        with self.assertRaises(ArchiveStoreError):
            StoredName.build(dt.date(2026, 1, 1), "Mit Leerzeichen", SHA, ".pdf")


class DocumentStoreTest(ArchiveCase):
    def test_add_stores_original_and_sidecar(self):
        doc = self.put(CONTENT, slug="beispiel-rechnung", datum=dt.date(2025, 12, 30))
        self.assertEqual(doc.index_path, f"dokumente/2025/2025-12-30_beispiel-rechnung_{SHA[:8]}.pdf")
        self.assertEqual(doc.original_path.read_bytes(), CONTENT)
        self.assertEqual(Sidecar.read(doc.sidecar_path).header.id, SHA)
        self.assertEqual(self.store.find(SHA), doc)
        self.assertIsNone(self.store.find("0" * 64))
        self.assertEqual(list(self.store.documents()), [doc])
        self.assertEqual(self.store.problems(), [])
        self.assertTrue(self.source(CONTENT).exists(), "the source is never removed by the store")

    def test_name_uses_intake_date_without_document_date(self):
        doc = self.put(CONTENT)
        self.assertTrue(doc.index_path.startswith("dokumente/2026/2026-11-29_"))

    def test_copy_must_match_header_id(self):
        with self.assertRaises(ArchiveStoreError):
            self.store.add(self.source(b"anderer Inhalt"), header_for(CONTENT), "", "beispiel")
        self.assertEqual([p for p in self.ctx.data_dir.documents.rglob("*") if p.is_file()], [])

    def test_md_original_is_refused(self):
        with self.assertRaises(ArchiveStoreError):
            self.store.add(self.source(CONTENT, "notiz.md"), header_for(CONTENT), "", "notiz")

    def test_leftover_original_is_reused(self):
        """an add interrupted after the copy: the next add finishes it (even under another slug)"""
        leftover = self.ctx.data_dir.documents / "2026" / f"2026-11-29_erster-versuch_{SHA[:8]}.pdf"
        AtomicWriter(leftover).copy_from(self.source(CONTENT))
        doc = self.put(CONTENT, slug="zweiter-versuch")
        self.assertEqual(doc.original_path, leftover)
        self.assertEqual(sorted(p.name for p in leftover.parent.iterdir()),
                         sorted([leftover.name, leftover.with_suffix(".md").name]))

    def test_a_different_file_under_the_name_is_never_overwritten(self):
        target = self.ctx.data_dir.documents / "2026" / f"2026-11-29_beispiel_{SHA[:8]}.pdf"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"fremd")
        # the leftover check sees a different hash, so the target name is tried and refused
        with self.assertRaisesRegex(ArchiveStoreError, "andere Datei"):
            self.put(CONTENT, slug="beispiel")
        self.assertEqual(target.read_bytes(), b"fremd")
        self.assertFalse(target.with_suffix(".md").exists())

    def test_second_add_of_the_same_content_is_refused(self):
        self.put(CONTENT)
        with self.assertRaisesRegex(ArchiveStoreError, "schon im Archiv"):
            self.put(CONTENT, slug="nochmal")

    def test_rewrite_is_atomic_and_refuses_a_changed_sidecar(self):
        doc = self.put(CONTENT, titel="Alt")
        new = self.store.rewrite(doc, doc.header.replace(titel="Neu"))
        self.assertEqual(Sidecar.read(doc.sidecar_path).header.titel, "Neu")
        self.assertEqual(new.text, doc.text)
        with self.assertRaisesRegex(ArchiveStoreError, "inzwischen geändert"):
            self.store.rewrite(doc, doc.header.replace(titel="Veraltet"))
        with self.assertRaises(ArchiveStoreError):
            self.store.rewrite(new, header_for(b"anders"))
        self.assertEqual(Sidecar.read(doc.sidecar_path).header.titel, "Neu")
        self.assertEqual(doc.original_path.read_bytes(), CONTENT)

    def test_problems(self):
        good = self.put(CONTENT)
        folder = good.original_path.parent
        (folder / "2026-01-01_ohne-begleitdatei_12345678.pdf").write_bytes(b"x")
        (folder / "2026-01-02_ohne-original_12345678.md").write_text("+++\n", encoding="utf-8")
        (folder / "Scan 0002.pdf").write_bytes(b"x")
        (folder / "temp_2026-01-03_halb_12345678.pdf").write_bytes(b"x")   # ignored
        (folder / "desktop.ini").write_bytes(b"x")                          # ignored
        (self.ctx.data_dir.documents / "lose.pdf").write_bytes(b"x")
        broken = folder / "2026-01-04_kaputt_aaaaaaaa.pdf"
        broken.write_bytes(b"y")
        broken.with_suffix(".md").write_text("kein Kopf", encoding="utf-8")
        wrong_id = folder / "2026-01-05_falsche-id_bbbbbbbb.pdf"
        wrong_id.write_bytes(b"z")
        Sidecar(header_for(b"z"), "").write(wrong_id.with_suffix(".md"))
        twin = folder / f"2026-01-06_zwilling_{SHA[:8]}.pdf"
        twin.write_bytes(CONTENT)
        Sidecar(good.header, "").write(twin.with_suffix(".md"))
        kinds = sorted((p.kind, p.path.rsplit("/", 1)[-1]) for p in self.store.problems())
        self.assertEqual(kinds, sorted([
            ("ohne_begleitdatei", "2026-01-01_ohne-begleitdatei_12345678.pdf"),
            ("ohne_original", "2026-01-02_ohne-original_12345678.md"),
            ("name", "Scan 0002.pdf"), ("name", "lose.pdf"),
            ("begleitdatei", "2026-01-04_kaputt_aaaaaaaa.md"),
            ("kennung", "2026-01-05_falsche-id_bbbbbbbb.pdf"),
            ("doppelt", good.sidecar_path.name),   # name order: the 2026-01-06 twin comes first
        ]))
        self.assertEqual([d.index_path for d in self.store.documents()], [self.store.index_path(twin)])


if __name__ == "__main__":
    unittest.main()
