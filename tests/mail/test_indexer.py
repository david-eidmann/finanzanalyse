import os
import unittest
from unittest import mock

from finanzanalyse.mail.finance_rule_set import FinanceRuleSet
from finanzanalyse.mail.mail_search import MailSearch
from finanzanalyse.mail.message_parser import MessageParser
from finanzanalyse.mail.message_reader import MessageReader
from finanzanalyse.mail.search_query import SearchQuery
from mail.indexed_mail_case import IndexedMailCase
from mail.mail_fixtures import make_message


class MailIndexerTest(IndexedMailCase):
    def test_first_run_counts_and_dedup(self):
        stats = self.run_index()
        self.assertEqual((stats.files, stats.files_unchanged), (3, 0))
        self.assertEqual(stats.messages_read, 6)
        self.assertEqual(stats.messages_new, 5)
        self.assertEqual(stats.copies_known, 1)
        self.assertEqual(stats.parse_errors, 0)
        self.assertEqual(stats.bytes_read, sum(map(len, (self.m1, self.m2, self.m3, self.m2, self.m4, self.m5))))
        index = self.open_index()
        self.assertEqual(self.scalar(index, "SELECT COUNT(*) FROM message"), 5)
        self.assertEqual(self.scalar(index, "SELECT COUNT(*) FROM copy"), 6)
        m2 = self.id_of(index, "plain2@example.de")
        self.assertEqual(self.scalar(index, "SELECT COUNT(*) FROM copy WHERE message_id = ?", m2), 2)
        folders = {r[0] for r in index.conn.execute("SELECT folder FROM mbox_file")}
        self.assertEqual(folders, {"INBOX", "INBOX/Rechnungen", "Sent"})

    def test_second_run_without_changes_reads_nothing(self):
        self.run_index()
        stats = self.run_index()
        self.assertEqual((stats.files, stats.files_unchanged), (3, 3))
        self.assertEqual((stats.messages_read, stats.bytes_read, stats.messages_new), (0, 0, 0))

    def test_append_reads_only_the_tail(self):
        self.run_index()
        new = make_message("new6@example.de", "Neue Mail", body="frisch", date="Fri, 27 Nov 2026 12:00:00 +0000")
        self.profile.append(self.profile.inbox, new)
        stats = self.run_index()
        self.assertEqual(stats.files_unchanged, 2)
        self.assertEqual(stats.files_rewritten, 0)
        self.assertEqual(stats.messages_new, 1)
        # the previous last message is read again (it may have been half written), nothing before it
        self.assertEqual(stats.bytes_read, len(self.m3) + len(new))
        self.assertLess(stats.bytes_read, len(self.m1) + len(self.m2) + len(self.m3))
        index = self.open_index()
        self.assertEqual(self.scalar(index, "SELECT COUNT(*) FROM message"), 6)
        self.assertEqual(self.scalar(index, "SELECT COUNT(*) FROM copy"), 7)

    def _bump_mtime(self, seconds: int) -> None:
        st = self.profile.inbox.stat()
        os.utime(self.profile.inbox, ns=(st.st_atime_ns, st.st_mtime_ns + seconds * 1_000_000_000))

    def test_deleted_flag_set_in_place(self):
        self.run_index()
        data = self.profile.inbox.read_bytes()
        changed = data.replace(b"X-Mozilla-Status: 0001", b"X-Mozilla-Status: 0009", 1)
        self.assertEqual(len(changed), len(data))
        self.profile.inbox.write_bytes(changed)
        self._bump_mtime(5)
        stats = self.run_index()
        self.assertEqual(stats.flags_changed, 1)
        self.assertEqual((stats.files_rewritten, stats.messages_new), (0, 0))
        index = self.open_index()
        search = MailSearch(index)
        self.assertEqual(search.search(SearchQuery(subject="Beitragsanpassung")), [])
        hits = search.search(SearchQuery(subject="Beitragsanpassung", include_deleted=True))
        self.assertEqual(len(hits), 1)
        self.assertTrue(hits[0].deleted)
        # the flag is cleared again the same way
        self.profile.inbox.write_bytes(data)
        self._bump_mtime(9)
        self.assertEqual(self.run_index().flags_changed, 1)
        self.assertEqual(len(search.search(SearchQuery(subject="Beitragsanpassung"))), 1)

    def test_compaction_rewrites_file_and_drops_removed_message(self):
        self.run_index()
        self.profile.write(self.profile.inbox, self.m2, self.m3)   # Thunderbird compacted: m1 is gone
        stats = self.run_index()
        self.assertEqual(stats.files_rewritten, 1)
        self.assertEqual(stats.orphans_removed, 1)
        index = self.open_index()
        search, reader = MailSearch(index), MessageReader(index)
        self.assertEqual(search.search(SearchQuery(subject="Beitragsanpassung")), [])
        self.assertIsNone(self.id_of(index, "gen1@example.de"))
        for key, subject in (("news3@example.de", "weekly digest"), ("plain2@example.de", "Urlaubsplanung")):
            message_id = self.id_of(index, key)
            self.assertEqual(len(search.search(SearchQuery(subject=subject))), 1)
            self.assertEqual(MessageParser().identity(reader.read(message_id)), key)
        # offsets moved: m3 now starts right after m2
        self.assertEqual(reader.read(self.id_of(index, "news3@example.de")).offset, len(self.m2))

    def test_removed_mbox_drops_its_messages(self):
        self.run_index()
        self.profile.rechnungen.unlink()
        stats = self.run_index()
        self.assertEqual((stats.files, stats.files_removed, stats.orphans_removed), (2, 1, 1))
        self.assertIsNone(self.id_of(self.open_index(), "re5@example.de"))

    def test_unparsable_message_is_recorded_and_run_continues(self):
        broken = make_message("broken@example.de", "BROKEN mail")
        self.profile.write(self.profile.inbox, self.m1, broken, self.m3)
        original = MessageParser.parse

        def fake_parse(parser, raw, *args, **kwargs):
            if b"BROKEN" in raw.data:
                raise ValueError("kaputtes MIME")
            return original(parser, raw, *args, **kwargs)

        with mock.patch.object(MessageParser, "parse", fake_parse):
            stats = self.run_index()
        self.assertEqual(stats.parse_errors, 1)
        index = self.open_index()
        row = index.conn.execute("SELECT * FROM message WHERE message_key = 'broken@example.de'").fetchone()
        self.assertIn("kaputtes MIME", row["parse_error"])
        self.assertIsNone(row["finance_class"])
        self.assertIsNotNone(self.id_of(index, "news3@example.de"), "messages after the broken one are indexed")
        self.assertEqual(self.scalar(index, "SELECT COUNT(*) FROM message"), 6)   # 3 inbox + m2/m4/m5

    def test_changed_rules_fingerprint_reclassifies(self):
        self.run_index()
        self.assertEqual(self.run_index().reclassified, 0)
        custom = FinanceRuleSet(
            {"min_score": 3, "high_score": 6,
             "weights": {"domain": 4, "subject": 3, "attachment": 2, "body": 1, "penalty": -3},
             "class": [{"name": "eigene_klasse", "domains": ["generali.de"], "keywords": []}]},
            "custom", "fingerprint-2")
        stats = self.run_index(custom)
        self.assertEqual((stats.reclassified, stats.messages_read), (5, 0))
        index = self.open_index()
        classes = dict(index.conn.execute("SELECT message_key, finance_class FROM message").fetchall())
        self.assertEqual(classes["gen1@example.de"], "eigene_klasse")
        self.assertIsNone(classes["plain2@example.de"])
        self.assertEqual(self.run_index(custom).reclassified, 0)

    def test_finance_classification_of_indexed_mail(self):
        self.run_index()
        index = self.open_index()
        row = index.conn.execute("SELECT * FROM message WHERE message_key = 'gen1@example.de'").fetchone()
        self.assertEqual((row["finance_class"], row["finance_level"]), ("versicherung", "hoch"))
        self.assertEqual(row["attachment_count"], 1)
        news = index.conn.execute("SELECT finance_class FROM message WHERE message_key = 'news3@example.de'").fetchone()
        self.assertIsNone(news[0])


if __name__ == "__main__":
    unittest.main()
