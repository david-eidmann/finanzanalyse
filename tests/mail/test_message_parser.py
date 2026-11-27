import base64
import unittest

from finanzanalyse.mail.header_decoder import HeaderDecoder
from finanzanalyse.mail.message_parser import MessageParser
from finanzanalyse.mail.mozilla_status import MozillaStatus
from finanzanalyse.mail.raw_message import RawMessage
from mail.mail_fixtures import PDF_BYTES, make_message, pdf_attachment


def parse(data: bytes, **kw):
    return MessageParser().parse(RawMessage(0, data), **kw)


class MessageParserTest(unittest.TestCase):
    def test_multipart_alternative_prefers_plain_text(self):
        p = parse(make_message("a@example.com", "s", body="Klartext Inhalt", html="<p>HTML <b>Inhalt</b></p>"))
        self.assertEqual(p.body_text.strip(), "Klartext Inhalt")

    def test_html_only_is_converted(self):
        p = parse(make_message("a@example.com", "s", body="", html="<html><head><style>x{}</style></head>"
                               "<body><p>Guten Tag</p><div>Ihre &amp; unsere Rechnung</div></body></html>"))
        self.assertIn("Guten Tag", p.body_text)
        self.assertIn("Ihre & unsere Rechnung", p.body_text)
        self.assertNotIn("<", p.body_text)
        self.assertNotIn("x{}", p.body_text)

    def test_rfc2047_subject_and_from(self):
        subject = "=?UTF-8?B?" + base64.b64encode("Kündigung bestätigt".encode()).decode() + "?="
        p = parse(make_message("a@example.com", subject, sender="=?ISO-8859-1?Q?K=FCndigung?= <info@Example.com>"))
        self.assertEqual(p.subject, "Kündigung bestätigt")
        self.assertEqual(p.from_name, "Kündigung")
        self.assertEqual(p.from_addr, "info@example.com")
        self.assertEqual(p.from_domain, "example.com")

    def test_unknown_charset_does_not_raise(self):
        p = parse(make_message("a@example.com", "=?x-foo?Q?abc_def?=", sender="=?x-foo?B?YWJj?= <a@example.com>"))
        self.assertIn("abc", p.subject)
        self.assertEqual(HeaderDecoder.charset("x-foo"), "cp1252")
        raw = make_message("b@example.com", "s", body="Text", content_type_charset="x-foo")
        self.assertEqual(parse(raw).body_text.strip(), "Text")

    # raw 8-bit header bytes reach HeaderDecoder un-replaced (RawHeaderPolicy) and decode as cp1252
    def test_raw_8bit_cp1252_header(self):
        raw = make_message("a@example.com", "SUBJ").replace(b"Subject: SUBJ", b"Subject: Gr\xfc\xdfe aus K\xf6ln")
        self.assertEqual(parse(raw).subject, "Grüße aus Köln")

    def test_raw_8bit_header_does_not_raise(self):
        raw = make_message("a@example.com", "SUBJ").replace(b"Subject: SUBJ", b"Subject: Gr" + bytes([0xFC, 0xDF]) + b"e")
        raw = raw.replace(b"From: Erika Muster", b"From: J" + bytes([0xFC]) + b"rgen")
        p = parse(raw)
        self.assertTrue(p.subject.startswith("Gr"))
        self.assertEqual(p.from_addr, "erika@example.com")

    def test_pdf_attachment_with_rfc2231_filename(self):
        disposition = "filename*=UTF-8''Beitragsrechnung%20K%C3%BCndigung.pdf"
        p = parse(make_message("a@example.com", "s", attachments=[("application/pdf", disposition, PDF_BYTES)]))
        self.assertEqual(len(p.attachments), 1)
        a = p.attachments[0]
        self.assertEqual((a.position, a.filename, a.content_type, a.size),
                         (0, "Beitragsrechnung Kündigung.pdf", "application/pdf", len(PDF_BYTES)))
        self.assertTrue(a.matches_type("pdf"))
        self.assertFalse(a.matches_type("docx"))
        self.assertEqual(p.attachment_names, "Beitragsrechnung Kündigung.pdf")

    def test_attachment_parts_numbered_like_parse(self):
        raw = RawMessage(0, make_message("a@example.com", "s", attachments=[pdf_attachment("a.pdf"),
                                                                           ("text/csv", 'filename="b.csv"', b"x;y\n")]))
        parser = MessageParser()
        infos = parser.parse(raw).attachments
        parts = parser.attachment_parts(parser.parse_message(raw))
        self.assertEqual([i for i, _ in parts], infos)
        self.assertEqual(parts[0][1], PDF_BYTES)

    def test_missing_message_id_gives_sha1_key(self):
        raw = make_message(None, "Ohne ID")
        key = MessageParser().identity(RawMessage(0, raw))
        self.assertTrue(key.startswith("sha1:"))
        self.assertEqual(key, parse(raw).message_key)
        self.assertNotEqual(key, MessageParser().identity(RawMessage(0, make_message(None, "Andere"))))

    def test_message_id_without_brackets_and_with(self):
        self.assertEqual(MessageParser().identity(RawMessage(0, make_message("abc.1@example.com", "s"))),
                         "abc.1@example.com")

    def test_date_header_and_separator_fallback(self):
        p = parse(make_message("a@example.com", "s", date="Tue, 26 Nov 2026 12:00:00 +0000"))
        self.assertRegex(p.date, r"^2026-11-26T\d\d:\d\d:\d\d$")
        p = parse(make_message("a@example.com", "s", date="", separator_date="Tue Nov 26 10:00:00 2026"))
        self.assertEqual(p.date, "2026-11-26T10:00:00")
        p = parse(make_message("a@example.com", "s", date="kein Datum"))
        self.assertEqual(p.date, "2026-11-26T10:00:00")

    def test_garbage_does_not_crash_identity(self):
        parser = MessageParser()
        for data in (b"", b"\xff\x00\xfe garbage", b"From \r\n\r\n", b"Message-ID: <\xff\xfe>\r\n\r\nx"):
            with self.subTest(data=data):
                self.assertTrue(parser.identity(RawMessage(0, data)))

    def test_body_is_capped_and_size_is_stored(self):
        raw = make_message("a@example.com", "s", body="abc " * 100)
        p = parse(raw, body_max_chars=50)
        self.assertEqual(len(p.body_text), 50)
        self.assertEqual(p.size, len(raw))
        self.assertGreater(len(parse(raw, body_max_chars=None).body_text), 300)


class MozillaStatusTest(unittest.TestCase):
    def test_deleted_flag(self):
        for status, deleted in (("0001", False), ("0009", True), ("0008", True), ("0000", False), ("0201", False)):
            with self.subTest(status=status):
                raw = RawMessage(0, make_message("a@example.com", "s", status=status))
                self.assertEqual(MozillaStatus.from_header_bytes(raw.header_bytes).deleted, deleted)

    def test_missing_status_is_not_deleted(self):
        s = MozillaStatus.from_header_bytes(b"Subject: x\r\n")
        self.assertIsNone(s.flags)
        self.assertFalse(s.deleted)


if __name__ == "__main__":
    unittest.main()
