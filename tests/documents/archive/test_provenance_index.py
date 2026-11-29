"""Herkunft, textabdruck and the version link in the archive index (migration 0201) and in
'dokumente zeige': refresh() gives the same tables as rebuild(), the repository reads them back."""
import datetime as dt
import hashlib
import json

from documents.archive.archive_case import ArchiveCase
from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.archive.sidecar import Sidecar

A = b"%PDF-1.4 erfundene Rechnung, Fassung aus der Mail"
B = b"%PDF-1.4 erfundene Rechnung, Scan derselben Rechnung"
C = b"%PDF-1.4 erfundene andere Rechnung"
FP = "f0" * 32
MAIL = Provenance.mail(datum=dt.date(2026, 11, 26), absender="Beispiel Service <service@beispiel.example>",
                       betreff="Ihre Rechnung", anhang="Rechnung_2027.pdf", message_id="abc@beispiel.example",
                       mail_id=4711)
FILE = Provenance(Provenance.FILE, pfad="D:\\ablage\\haus\\rechnung.pdf", geaendert=dt.datetime(2023, 5, 1, 12, 0))
INBOX = Provenance(Provenance.INBOX, pfad="Scan_0012.pdf", geaendert=dt.datetime(2026, 11, 29, 8, 15))


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class ProvenanceIndexTest(ArchiveCase):
    def fill(self):
        a = self.put(A, slug="beispiel-rechnung", titel="Rechnung", textabdruck=FP, herkunft=(MAIL, FILE))
        b = self.put(B, slug="beispiel-rechnung-scan", titel="Rechnung (Scan)", fassung_von=sha(A),
                     herkunft=(INBOX,), name="Scan_0012.pdf")
        c = self.put(C, slug="beispiel-andere", titel="Andere Rechnung", nicht_fassung_von=(sha(A), sha(B)))
        return a, b, c

    def assert_refresh_equals_rebuild(self):
        self.index().refresh(quiet=True)
        after_refresh = self.table_dump()
        self.index().rebuild()
        self.assertEqual(after_refresh, self.table_dump())

    def test_index_reads_the_new_keys(self):
        self.fill()
        self.index().rebuild()
        a, b, c = (self.repo.find_sha(sha(x)) for x in (A, B, C))
        self.assertEqual((a.origins, a.text_fingerprint, a.version_of, a.not_version_of), ((MAIL, FILE), FP, "", ()))
        self.assertEqual((b.origins, b.version_of), ((INBOX,), sha(A)))
        self.assertEqual(c.not_version_of, (sha(A), sha(B)), "sidecar order")
        self.assertEqual([d.sha256 for d in self.repo.by_text_fingerprint(FP)], [sha(A)])
        self.assertEqual(self.repo.by_text_fingerprint(""), [])
        self.assertEqual([d.sha256 for d in self.repo.versions_of(sha(A))], [sha(B)])
        self.assertEqual(self.repo.versions_of(sha(B)), [])
        data = a.to_dict()
        self.assertEqual(data["herkunft"], [MAIL.to_dict(), FILE.to_dict()])
        self.assertEqual((data["textabdruck"], data["fassung_von"], c.to_dict()["nicht_fassung_von"]),
                         (FP, "", [sha(A), sha(B)]))
        row = self.db.query_one("SELECT * FROM document_origin WHERE sha256 = ? AND position = 2", (sha(A),))
        self.assertEqual((row["kind"], row["path"], row["modified_at"], row["message_key"]),
                         ("datei", FILE.pfad, "2023-05-01T12:00:00", ""))

    def test_refresh_equals_rebuild_after_each_change(self):
        a, b, c = self.fill()
        self.assert_refresh_equals_rebuild()
        with self.subTest("origin added"):
            Sidecar(a.header.with_provenance(INBOX), a.text).write(a.sidecar_path)
            self.assertEqual(self.index().refresh(quiet=True).read, 1)
            self.assertEqual(self.repo.find_sha(sha(A)).origins, (MAIL, FILE, INBOX))
            self.assert_refresh_equals_rebuild()
        with self.subTest("version link removed, distinct changed"):
            Sidecar(b.header.replace(fassung_von="", herkunft=()), b.text).write(b.sidecar_path)
            Sidecar(c.header.replace(nicht_fassung_von=(sha(B),)), c.text).write(c.sidecar_path)
            self.index().refresh(quiet=True)
            self.assertEqual(self.repo.versions_of(sha(A)), [])
            self.assertEqual(self.repo.find_sha(sha(C)).not_version_of, (sha(B),))
            self.assert_refresh_equals_rebuild()
        with self.subTest("document removed"):
            a.sidecar_path.unlink()
            self.index().refresh(quiet=True)
            self.assertEqual(self.db.query_one("SELECT count(*) FROM document_origin WHERE sha256 = ?",
                                               (sha(A),))[0], 0)
            self.assert_refresh_equals_rebuild()

    def test_index_document_replaces_the_rows(self):
        a, _, _ = self.fill()
        self.index().rebuild()
        doc = self.store.rewrite(a, a.header.replace(herkunft=(INBOX,), textabdruck=""))
        self.index().index_document(doc)
        self.assertEqual(self.repo.find_sha(sha(A)).origins, (INBOX,))
        self.assertEqual(self.repo.by_text_fingerprint(FP), [])
        self.assert_refresh_equals_rebuild()

    def test_zeige_shows_origin_and_versions(self):
        self.fill()
        code, out, err = self.finanz("dokumente", "zeige", sha(A)[:8])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Herkunft         Mail vom 26.11.2026 von Beispiel Service", out)
        self.assertIn("Datei D:\\ablage\\haus\\rechnung.pdf (geändert 01.05.2023 12:00)", out)
        self.assertIn(f"Fassungen        {sha(B)[:8]} ", out)
        self.assertNotIn("Fassung von", out)
        code, out, _ = self.finanz("dokumente", "zeige", sha(B)[:8])
        self.assertIn(f"Fassung von      {sha(A)[:8]} 2026-11-29_beispiel-rechnung_", out)
        self.assertIn("Eingang Scan_0012.pdf (geändert 29.11.2026 08:15)", out)
        code, out, _ = self.finanz("dokumente", "zeige", sha(A)[:8], "--json")
        data = json.loads(out)
        self.assertEqual((data["fassungen"], data["textabdruck"], data["herkunft"][0]["message_id"]),
                         ([sha(B)], FP, "abc@beispiel.example"))

    def test_zeige_of_a_version_whose_main_is_gone(self):
        self.put(B, slug="beispiel-rechnung-scan", fassung_von="9" * 64)
        code, out, _ = self.finanz("dokumente", "zeige", sha(B)[:8])
        self.assertEqual(code, 0)
        self.assertIn(f"Fassung von      {'9' * 8} (nicht im Archiv)", out)

    def test_zeige_without_new_keys_shows_no_new_lines(self):
        self.put(C, slug="beispiel-andere")
        code, out, _ = self.finanz("dokumente", "zeige", sha(C)[:8])
        for label in ("Herkunft", "Fassung"):
            self.assertNotIn(label, out)
