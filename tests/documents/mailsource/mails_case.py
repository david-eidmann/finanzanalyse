"""Test base for 'dokumente mails': an IntakeCase data dir (TranscriberFactory.create patched, no
network, no key) plus a fake Thunderbird profile with invented mails, indexed through the mail
module into <data dir>/mail_index.db as 'finanz mail index' would. Attachments are small real PDFs
(StatementPdfWriter) with invented text, so pages and hashes are real."""
import json
from pathlib import Path

from documents.intake.intake_case import IntakeCase
from finanzanalyse.mail.finance_filter import FinanceFilter
from finanzanalyse.mail.finance_rule_set import FinanceRuleSet
from finanzanalyse.mail.mail_index import MailIndex
from finanzanalyse.mail.mail_indexer import MailIndexer
from finanzanalyse.mail.thunderbird_profile import ThunderbirdProfile
from mail.mail_fixtures import FakeProfile, make_message

PNG_HEADER = b"\x89PNG\r\n\x1a\n"


class MailsCase(IntakeCase):
    def setUp(self):
        super().setUp()
        self.profile = FakeProfile(self.tmp)
        self.index_path = self.data / "mail_index.db"
        self.staging = self.data / "inbox" / "mail" / "_archivlauf"
        self._pdfs = self.tmp / "pdfs"

    # --- material ------------------------------------------------------------------------------------
    def pdf_bytes(self, name: str, *lines: str) -> bytes:
        return self.pdf(self._pdfs / name, *(lines or (f"Erfundenes Schreiben {name}",))).read_bytes()

    @staticmethod
    def attachment(name: str | None, data: bytes, ctype: str = "application/pdf") -> tuple[str, str, bytes]:
        return (ctype, f'filename="{name}"' if name else "inline", data)

    @staticmethod
    def image(kb: int, ctype: str = "image/png") -> bytes:
        return PNG_HEADER + bytes(range(256)) * (kb * 4)       # kb * 1024 bytes plus the header

    @staticmethod
    def mail(key: str, subject: str, sender: str, attachments: list, date: str = "Thu, 26 Nov 2026 12:00:00 +0000",
             body: str = "Anbei Ihre Rechnung zum Vertrag.", status: str = "0001",
             to: str = "gunnar@example.de") -> bytes:
        return make_message(key, subject, sender=sender, body=body, date=date, attachments=attachments,
                            status=status, to=to)

    def index(self, *messages: bytes) -> None:
        """the messages into the profile's INBOX and the mail index of the data dir"""
        self.profile.write(self.profile.inbox, *messages)
        with MailIndex(self.index_path) as index:
            MailIndexer(index, FinanceFilter(FinanceRuleSet.load())).run(
                ThunderbirdProfile(self.profile.path).mailbox_files())

    def mail_id(self, key: str) -> int:
        with MailIndex(self.index_path) as index:
            row = index.conn.execute("SELECT id FROM message WHERE message_key = ?", (key,)).fetchone()
        self.assertIsNotNone(row, key)
        return row[0]

    # --- running -------------------------------------------------------------------------------------
    def mails(self, *argv) -> tuple[int, str, str]:
        return self.finanz("dokumente", "mails", *argv)

    def mails_json(self, *argv, code: int = 0) -> dict:
        rc, out, err = self.mails(*argv, "--json")
        self.assertEqual(rc, code, out + err)
        return json.loads(out)

    @staticmethod
    def names(data: dict, status: str | None = None) -> list[str]:
        return sorted(Path(f["quelle"].replace("\\", "/")).name for f in data["dateien"]
                      if status is None or f["status"] == status)

    def assert_no_staging(self) -> None:
        self.assertFalse(self.staging.exists(), "staging folder left behind")
