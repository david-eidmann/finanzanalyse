import unittest
from unittest import mock

from finanzanalyse.mail.mail_error import MailError
from finanzanalyse.mail.mbox_splitter import MboxSplitter
from mail.mail_fixtures import make_message
from support.scratch_dirs import TempDirTestCase


class MboxSplitterTest(TempDirTestCase):
    def mbox(self, *messages: bytes):
        path = self.tmp / "INBOX"
        path.write_bytes(b"".join(messages))
        return path

    def test_offsets_and_lengths_are_exact(self):
        msgs = [make_message(f"m{i}@example.com", f"Betreff {i}", body="x" * (10 * i + 5)) for i in range(4)]
        path = self.mbox(*msgs)
        found = list(MboxSplitter(path).messages())
        self.assertEqual(len(found), 4)
        pos = 0
        for raw, expected in zip(found, msgs):
            self.assertEqual(raw.offset, pos)
            self.assertEqual(raw.length, len(expected))
            self.assertEqual(raw.data, expected)
            pos += len(expected)

    def test_escaped_from_line_is_no_separator(self):
        m = make_message("a@example.com", "x", body="Zeile\r\n\r\n>From me to you\r\n\r\nEnde")
        found = list(MboxSplitter(self.mbox(m, make_message("b@example.com", "y"))).messages())
        self.assertEqual(len(found), 2)
        self.assertIn(b">From me", found[0].data)
        self.assertIn(b"\nFrom me to you", b"\n" + found[0].message_bytes, "mboxrd unescaping")

    def test_unescaped_from_without_date_is_no_separator(self):
        m = make_message("a@example.com", "x", body="Eins\r\n\r\nFrom here on we talk\r\n\r\nEnde")
        found = list(MboxSplitter(self.mbox(m)).messages())
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].length, len(m))

    def test_classic_separator_after_blank_line(self):
        first = make_message("a@example.com", "x")
        second = b"From sender@example.com Tue Nov 26 10:00:00 2026\nSubject: classic\n\nBody\n"
        found = list(MboxSplitter(self.mbox(first, second)).messages())
        self.assertEqual([r.offset for r in found], [0, len(first)])

    def test_start_offset(self):
        msgs = [make_message(f"m{i}@example.com", f"S{i}") for i in range(3)]
        path = self.mbox(*msgs)
        found = list(MboxSplitter(path).messages(len(msgs[0])))
        self.assertEqual([r.offset for r in found], [len(msgs[0]), len(msgs[0]) + len(msgs[1])])
        self.assertEqual(found[1].data, msgs[2])
        self.assertEqual(list(MboxSplitter(path).messages(len(b"".join(msgs)))), [])

    def test_start_offset_not_at_a_message_raises(self):
        path = self.mbox(make_message("a@example.com", "x"))
        with self.assertRaises(MailError):
            list(MboxSplitter(path).messages(10))

    def test_empty_file(self):
        self.assertEqual(list(MboxSplitter(self.mbox()).messages()), [])

    def test_small_chunks_give_the_same_result(self):
        msgs = [make_message(f"m{i}@example.com", f"S{i}", body=("Zeile\r\n" * 50) + ">From x\r\n")
                for i in range(5)]
        path = self.mbox(*msgs)
        expected = [(r.offset, r.data) for r in MboxSplitter(path).messages()]
        self.assertEqual(len(expected), 5)
        for chunk in (7, 64, 100, 513):
            with self.subTest(chunk=chunk), mock.patch.object(MboxSplitter, "CHUNK", chunk):
                self.assertEqual([(r.offset, r.data) for r in MboxSplitter(path).messages()], expected)
                self.assertEqual([r.offset for r in MboxSplitter(path).messages(expected[2][0])],
                                 [e[0] for e in expected[2:]])

    def test_nine_megabyte_message_spans_default_chunks(self):
        big_body = ("0123456789abcdef" * 4 + "\r\n") * (9 * 1024 * 1024 // 66)
        big = make_message("big@example.com", "gross", body=big_body)
        self.assertGreater(len(big), 9 * 1024 * 1024)
        before, after = make_message("a@example.com", "davor"), make_message("z@example.com", "danach")
        found = list(MboxSplitter(self.mbox(before, big, after)).messages())
        self.assertEqual([r.length for r in found], [len(before), len(big), len(after)])
        self.assertEqual(found[1].offset, len(before))
        self.assertEqual(found[2].data, after)


if __name__ == "__main__":
    unittest.main()
