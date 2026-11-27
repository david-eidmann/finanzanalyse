"""Test base: a fake profile with five invented messages and helpers to index it."""
from finanzanalyse.mail.finance_filter import FinanceFilter
from finanzanalyse.mail.finance_rule_set import FinanceRuleSet
from finanzanalyse.mail.mail_index import MailIndex
from finanzanalyse.mail.mail_indexer import MailIndexer
from finanzanalyse.mail.thunderbird_profile import ThunderbirdProfile
from mail.mail_fixtures import FakeProfile, make_message, pdf_attachment
from support.scratch_dirs import TempDirTestCase


class IndexedMailCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self._open_indexes = []
        self.profile = FakeProfile(self.tmp)
        self.index_path = self.tmp / "mail_index.db"
        self.m1 = make_message(
            "gen1@example.de", "Beitragsanpassung Kfz DA-X 1818", sender="Generali Service <service@generali.de>",
            body="Ihre Police DA-X 1818 wird zum Jahreswechsel teurer.", date="Thu, 26 Nov 2026 12:00:00 +0000",
            attachments=[pdf_attachment("Beitragsrechnung_2027.pdf")])
        self.m2 = make_message("plain2@example.de", "Urlaubsplanung", body="Wir fahren im Sommer nach Italien.",
                               date="Thu, 15 Oct 2026 12:00:00 +0000")
        self.m3 = make_message("news3@example.de", "Your weekly digest", sender="GitHub <noreply@github.com>",
                               body="Repository activity", date="Tue, 01 Sep 2026 12:00:00 +0000")
        self.m4 = make_message("sent4@example.de", "Antwort an Hausverwaltung",
                               sender="Gunnar Beispiel <gunnar@example.de>", to="hv@example.com",
                               body="Danke fuer die Info.", date="Sun, 01 Nov 2026 12:00:00 +0000")
        self.m5 = make_message(
            "re5@example.de", "Jahresabrechnung Strom 2026",
            sender="Stadtwerke Beispiel <rechnung@stadtwerke-beispiel.example>",
            body="Anbei Ihre Abrechnung.", date="Fri, 20 Nov 2026 12:00:00 +0000",
            attachments=[("application/pdf", 'filename="abrechnung.pdf"', b"%PDF-1.4 other")])
        self.profile.write(self.profile.inbox, self.m1, self.m2, self.m3)
        self.profile.write(self.profile.sent, self.m2, self.m4)      # m2 also in Sent: same Message-ID
        self.profile.write(self.profile.rechnungen, self.m5)

    def open_index(self) -> MailIndex:
        index = MailIndex(self.index_path)
        self._open_indexes.append(index)
        return index

    def tearDown(self):
        for index in self._open_indexes:   # Windows cannot delete an open SQLite file
            index.close()
        super().tearDown()

    def run_index(self, rules: FinanceRuleSet | None = None):
        """one run with a freshly opened index (as a separate 'finanz mail index' call would do)"""
        with MailIndex(self.index_path) as index:
            indexer = MailIndexer(index, FinanceFilter(rules or FinanceRuleSet.load()))
            return indexer.run(ThunderbirdProfile(self.profile.path).mailbox_files())

    @staticmethod
    def scalar(index: MailIndex, sql: str, *params):
        return index.conn.execute(sql, params).fetchone()[0]

    @staticmethod
    def id_of(index: MailIndex, message_key: str) -> int | None:
        row = index.conn.execute("SELECT id FROM message WHERE message_key = ?", (message_key,)).fetchone()
        return row[0] if row else None
