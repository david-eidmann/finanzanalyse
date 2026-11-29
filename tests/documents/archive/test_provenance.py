"""Provenance (where a file was found), TextFingerprint and the mail fields of MailInboxItem."""
import datetime as dt
import hashlib
import json
import os
import unittest

from documents.archive.archive_case import header_for
from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.archive.text_fingerprint import TextFingerprint
from finanzanalyse.documents.documents_error import DocumentsError
from finanzanalyse.documents.mail_inbox_item import MailInboxItem
from finanzanalyse.documents.transcription.page_markers import PageMarkers
from support.scratch_dirs import TempDirTestCase

MAIL = Provenance.mail(datum=dt.date(2026, 11, 26), absender="Beispiel Service <service@beispiel.example>",
                       betreff="Ihre Rechnung", anhang="Rechnung_2027.pdf", message_id="abc@beispiel.example",
                       mail_id=4711)


class ProvenanceTest(TempDirTestCase):
    def test_file_and_inbox_only_read_stat(self):
        path = self.tmp / "Scan_0012.pdf"
        path.write_bytes(b"%PDF erfunden")
        os.utime(path, (1_700_000_000, 1_700_000_000.75))
        before = (path.read_bytes(), path.stat().st_mtime_ns, sorted(p.name for p in self.tmp.iterdir()))
        file, inbox = Provenance.file(path), Provenance.inbox(path)
        self.assertEqual(before, (path.read_bytes(), path.stat().st_mtime_ns, sorted(p.name for p in self.tmp.iterdir())))
        expected = dt.datetime.fromtimestamp(1_700_000_000)
        self.assertEqual((file.art, file.pfad, file.geaendert), (Provenance.FILE, str(path.absolute()), expected))
        self.assertEqual((inbox.art, inbox.pfad, inbox.geaendert), (Provenance.INBOX, "Scan_0012.pdf", expected))
        self.assertEqual(file.geaendert.microsecond, 0)

    def test_file_keeps_the_path_as_given(self):
        (self.tmp / "ordner").mkdir()
        path = self.tmp / "ordner" / ".." / "x.pdf"
        path.write_bytes(b"x")
        self.assertEqual(Provenance.file(path).pfad, str(path.absolute()), "not resolved")

    def test_missing_file_is_a_named_error(self):
        with self.assertRaisesRegex(DocumentsError, "weg.pdf"):
            Provenance.inbox(self.tmp / "weg.pdf")

    def test_invalid_kind_or_missing_path(self):
        with self.assertRaises(DocumentsError):
            Provenance("brief")
        with self.assertRaises(DocumentsError):
            Provenance(Provenance.FILE)

    def test_same_place(self):
        t = dt.datetime(2026, 11, 29, 8, 15)
        cases = [
            (MAIL, Provenance.mail(datum=None, absender="", betreff="anders", anhang="Rechnung_2027.pdf",
                                   message_id="abc@beispiel.example"), True),
            (MAIL, Provenance.mail(datum=MAIL.datum, absender="", betreff="", anhang="Anlage.pdf",
                                   message_id="abc@beispiel.example", mail_id=4711), False),
            (MAIL, Provenance.mail(datum=MAIL.datum, absender="", betreff="", anhang="Rechnung_2027.pdf",
                                   message_id="", mail_id=4711), True),
            (MAIL, Provenance.mail(datum=dt.date(2026, 1, 1), absender="", betreff="", anhang="Rechnung_2027.pdf",
                                   message_id="", mail_id=4711), False),
            (Provenance(Provenance.FILE, pfad="D:\\Ablage\\x.pdf"), Provenance(Provenance.FILE, pfad="d:\\ablage\\X.pdf"),
             os.name == "nt"),
            (Provenance(Provenance.FILE, pfad="D:\\a.pdf"), Provenance(Provenance.INBOX, pfad="D:\\a.pdf"), False),
            (Provenance(Provenance.INBOX, pfad="a.pdf", geaendert=t), Provenance(Provenance.INBOX, pfad="a.pdf", geaendert=t), True),
            (Provenance(Provenance.INBOX, pfad="a.pdf", geaendert=t),
             Provenance(Provenance.INBOX, pfad="a.pdf", geaendert=t.replace(minute=16)), False),
        ]
        for i, (a, b, same) in enumerate(cases):
            with self.subTest(i):
                self.assertEqual(a.same_place(b), same)
                self.assertEqual(b.same_place(a), same)

    def test_with_provenance_keeps_the_same_object_for_a_known_place(self):
        h = header_for(b"x")
        once = h.with_provenance(MAIL)
        self.assertEqual(once.herkunft, (MAIL,))
        self.assertIs(once.with_provenance(MAIL), once)
        inbox = Provenance(Provenance.INBOX, pfad="a.pdf")
        self.assertEqual(once.with_provenance(inbox).herkunft, (MAIL, inbox))
        self.assertIsInstance(h.replace(herkunft=[MAIL], nicht_fassung_von=["a" * 64]).herkunft, tuple)

    def test_line_and_dict(self):
        self.assertEqual(MAIL.line(), "Mail vom 26.11.2026 von Beispiel Service <service@beispiel.example> "
                                      "„Ihre Rechnung“, Anhang Rechnung_2027.pdf")
        f = Provenance(Provenance.FILE, pfad="D:\\ablage\\r.pdf", geaendert=dt.datetime(2023, 5, 1, 12, 0))
        self.assertEqual(f.line(), "Datei D:\\ablage\\r.pdf (geändert 01.05.2023 12:00)")
        self.assertEqual(Provenance(Provenance.INBOX, pfad="Scan.pdf").line(), "Eingang Scan.pdf")
        self.assertEqual(f.to_dict(), {"art": "datei", "pfad": "D:\\ablage\\r.pdf", "geaendert": "2023-05-01T12:00:00"})
        self.assertEqual(MAIL.to_dict()["datum"], "2026-11-26")
        self.assertEqual(set(MAIL.to_dict()), {"art", *Provenance.MAIL_KEYS})
        json.dumps(MAIL.to_dict())


class TextFingerprintTest(unittest.TestCase):
    WORDS = " ".join(f"Posten{i} kostet {i},00 Euro" for i in range(20))

    def local(self, *pages: str) -> str:
        parts = []
        for n, text in enumerate(pages, 1):
            parts += [PageMarkers.marker(n), text or TextFingerprint.EMPTY_PAGE]
        return "\n\n".join(parts) + "\n"

    def test_layout_does_not_matter(self):
        fp = TextFingerprint.of(self.local(self.WORDS))
        self.assertRegex(fp, "^[0-9a-f]{64}$")
        half = len(self.WORDS) // 2
        other = self.local(self.WORDS[:half].upper(), "", self.WORDS[half:].replace(" ", "\n  "))
        self.assertEqual(TextFingerprint.of(other), fp, "pages, empty pages, case and line breaks are ignored")
        self.assertEqual(TextFingerprint.of(self.local(self.WORDS.replace("Euro", "Ｅｕｒｏ"))), fp, "NFKC")
        self.assertNotEqual(TextFingerprint.of(self.local(self.WORDS.replace("19,00", "18,00"))), fp)

    def test_too_little_text_gives_none(self):
        self.assertEqual(TextFingerprint.of(None), "")
        self.assertEqual(TextFingerprint.of(""), "")
        self.assertEqual(TextFingerprint.of(self.local("Kurz", "")), "")
        just = "x" * TextFingerprint.MIN_CHARS
        self.assertEqual(TextFingerprint.of(just[:-1] + "  \n"), "")
        self.assertEqual(TextFingerprint.of(self.local(just)), hashlib.sha256(just.encode()).hexdigest())


class MailInboxItemProvenanceTest(TempDirTestCase):
    def item(self, meta: dict) -> MailInboxItem:
        folder = self.tmp / "17"
        folder.mkdir(exist_ok=True)
        file = folder / "Rechnung.pdf"
        file.write_bytes(b"%PDF erfunden")
        MailInboxItem.sidecar_of(file).write_text(json.dumps(meta), encoding="utf-8")
        return MailInboxItem.load(file)

    def test_older_json_without_the_new_fields(self):
        item = self.item({"date": "2026-11-26T10:00:00", "subject": "Ihre Rechnung", "original_name": None})
        self.assertEqual((item.message_id, item.sender, item.index_id), ("", "", None))
        p = item.provenance()
        self.assertEqual((p.art, p.datum, p.betreff, p.anhang, p.message_id, p.mail_id),
                         ("mail", dt.date(2026, 11, 26), "Ihre Rechnung", "Rechnung.pdf", "", None))

    def test_new_json(self):
        item = self.item({"index_id": 4711, "message_id": "abc@beispiel.example", "date": "2026-11-26",
                          "from": "Beispiel Service <service@beispiel.example>", "subject": "Ihre Rechnung",
                          "original_name": "Rechnung_2027.pdf"})
        self.assertEqual(item.provenance(), MAIL)

    def test_wrong_types_are_named(self):
        for meta, key in (({"index_id": "4711"}, "index_id"), ({"index_id": True}, "index_id"),
                          ({"message_id": 5}, "message_id"), ({"from": ["x"]}, "from")):
            with self.subTest(key=key), self.assertRaisesRegex(DocumentsError, key):
                self.item(meta)


if __name__ == "__main__":
    unittest.main()
