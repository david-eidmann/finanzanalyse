import io
import json
import os
import sys
import time
import unittest
from unittest import mock

from finanzanalyse.cli.main import Cli
from finanzanalyse.cli.output import Output
from mail.indexed_mail_case import IndexedMailCase
from mail.mail_fixtures import PDF_BYTES, make_message
from support.fake_keyring import FakeKeyring


class MailCommandsTest(IndexedMailCase):
    """end to end through the CLI: init, index, search, show, extract, checked, status"""

    def setUp(self):
        super().setUp()
        self.data = self.tmp / "daten"
        self.keyring = FakeKeyring()
        self.assertEqual(self.finanz("init")[0], 0)
        settings = self.data / "settings.toml"
        toml_path = str(self.profile.path).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[mail]\nthunderbird_profile = "{toml_path}"\n'.encode())

    def finanz(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        cli = Cli(Output(out, err), key_backend=self.keyring)
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            code = cli.run(["--data-dir", str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()

    def search_json(self, *args) -> list[dict]:
        code, out, err = self.finanz("mail", "search", "--json", *args)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_index_search_show_extract_status(self):
        before = self.profile.snapshot()
        code, out, err = self.finanz("mail", "index", "--quiet")
        self.assertEqual(code, 0, out + err)
        self.assertIn("5 neue Mails", out)
        self.assertIn("1 weitere Kopien", out)
        self.assertTrue((self.data / "mail_index.db").is_file())

        hits = self.search_json()
        self.assertEqual(len(hits), 5)
        self.assertEqual(hits[0]["subject"], "Beitragsanpassung Kfz DA-X 1818")
        self.assertEqual(self.search_json("--from", "generali")[0]["from_addr"], "service@generali.de")
        self.assertEqual([h["finance_class"] for h in self.search_json("--finance", "--class", "versicherung")],
                         ["versicherung"])
        gen = self.search_json("--fts", '"DA-X 1818"')
        self.assertEqual(len(gen), 1)
        msg_id = gen[0]["id"]
        self.assertEqual(gen[0]["attachments"][0]["filename"], "Beitragsrechnung_2027.pdf")
        self.assertIn("preis", gen[0]["finance_signals"])

        code, out, _ = self.finanz("mail", "search", "Italien")
        self.assertEqual(code, 0)
        self.assertIn("Urlaubsplanung", out)
        self.assertIn("1 Treffer", out)
        code, out, _ = self.finanz("mail", "search", "Spanien")
        self.assertIn("keine passende Mail", out)

        code, out, err = self.finanz("mail", "show", str(msg_id))
        self.assertEqual(code, 0, err)
        self.assertIn("Betreff:  Beitragsanpassung Kfz DA-X 1818", out)
        self.assertIn("Anhang 0: Beitragsrechnung_2027.pdf", out)
        self.assertIn("wird zum Jahreswechsel teurer", out)
        self.assertIn("versicherung/hoch", out)

        code, out, err = self.finanz("mail", "extract", str(msg_id))
        self.assertEqual(code, 0, err)
        target = self.data / "inbox" / "mail" / str(msg_id)
        self.assertEqual(sorted(p.name for p in target.iterdir()),
                         ["Beitragsrechnung_2027.pdf", "Beitragsrechnung_2027.pdf.json", "message.eml",
                          "message.eml.json"])
        self.assertEqual((target / "Beitragsrechnung_2027.pdf").read_bytes(), PDF_BYTES)
        self.assertIn(b"Subject: Beitragsanpassung Kfz DA-X 1818", (target / "message.eml").read_bytes())
        side = json.loads((target / "Beitragsrechnung_2027.pdf.json").read_text(encoding="utf-8"))
        self.assertEqual(side["message_id"], "gen1@example.de")
        self.assertEqual(side["subject"], "Beitragsanpassung Kfz DA-X 1818")
        self.assertEqual(side["original_name"], "Beitragsrechnung_2027.pdf")
        self.assertEqual(side["content_type"], "application/pdf")
        self.assertEqual(side["size"], len(PDF_BYTES))
        eml_side = json.loads((target / "message.eml.json").read_text(encoding="utf-8"))
        self.assertIsNone(eml_side["original_name"])
        # only the attachments of one type, to another target
        other = self.tmp / "other"
        code, out, err = self.finanz("mail", "extract", str(msg_id), "--attachments", "--type", "docx",
                                     "--target", str(other))
        self.assertEqual(code, 0, err)
        self.assertIn("kein passender Anhang", out)
        self.assertEqual(list(other.rglob("*.json")), [])

        code, out, err = self.finanz("mail", "status")
        self.assertEqual(code, 0, err)
        self.assertIn("5 Mails (6 Ablageorte", out)
        self.assertIn("imap.example.de", out)

        self.assertEqual(self.profile.snapshot(), before, "the Thunderbird profile must stay byte-identical")

    def test_checked_and_new(self):
        self.assertEqual(self.finanz("mail", "index", "--quiet")[0], 0)
        code, _, err = self.finanz("mail", "search", "--new")
        self.assertEqual(code, 1)
        self.assertIn("mail checked", err)
        code, out, _ = self.finanz("mail", "checked")
        self.assertEqual(code, 0)
        self.assertIn("geprüft", out)
        code, out, _ = self.finanz("mail", "checked", "--show")
        self.assertNotIn("nie", out)
        code, out, _ = self.finanz("mail", "search", "--new")
        self.assertIn("keine passende Mail", out)

        time.sleep(1.1)   # the mark has a resolution of one second
        new = make_message("new6@example.de", "Neue Rechnung", body="frisch", date="Fri, 27 Nov 2026 12:00:00 +0000")
        self.profile.append(self.profile.inbox, new)
        self.assertEqual(self.finanz("mail", "index", "--quiet")[0], 0)
        found = self.search_json("--new")
        self.assertEqual([h["subject"] for h in found], ["Neue Rechnung"])
        self.assertEqual(len(self.search_json()), 6)

    def test_checked_rejects_bad_date(self):
        self.finanz("mail", "index", "--quiet")
        code, _, err = self.finanz("mail", "checked", "--at", "gestern")
        self.assertEqual(code, 1)
        self.assertIn("--at", err)

    def test_errors_are_reported_without_traceback(self):
        code, _, err = self.finanz("mail", "search", "x")
        self.assertEqual(code, 1)
        self.assertIn("Mail-Index", err)
        self.assertNotIn("Traceback", err)
        self.finanz("mail", "index", "--quiet")
        code, _, err = self.finanz("mail", "show", "9999")
        self.assertEqual(code, 1)
        self.assertIn("9999", err)
        code, _, err = self.finanz("mail", "search", "--since", "kaputt")
        self.assertEqual(code, 1)

    def test_missing_profile_is_a_clear_error(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes().replace(b"/profile", b"/nirgendwo"))
        code, _, err = self.finanz("mail", "index")
        self.assertEqual(code, 1)
        self.assertIn("Thunderbird-Profil", err)

    def test_unknown_mail_setting_is_rejected(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b'tippfehler = "x"\n')
        code, _, err = self.finanz("mail", "index")
        self.assertEqual(code, 1)
        self.assertIn("tippfehler", err)

    def test_reclassify_and_rebuild(self):
        self.finanz("mail", "index", "--quiet")
        code, out, err = self.finanz("mail", "index", "--reclassify")
        self.assertEqual(code, 0, err)
        self.assertIn("5 Mails", out)
        code, out, err = self.finanz("mail", "index", "--rebuild", "--quiet")
        self.assertEqual(code, 0, err)
        self.assertIn("5 neue Mails", out)
        self.assertEqual(len(self.search_json()), 5)

    def test_deleted_mail_hidden_unless_requested(self):
        self.finanz("mail", "index", "--quiet")
        data = self.profile.rechnungen.read_bytes()
        self.profile.rechnungen.write_bytes(data.replace(b"X-Mozilla-Status: 0001", b"X-Mozilla-Status: 0009", 1))
        st = self.profile.rechnungen.stat()
        os.utime(self.profile.rechnungen, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        self.finanz("mail", "index", "--quiet")
        self.assertEqual(len(self.search_json()), 4)
        deleted = self.search_json("--deleted")
        self.assertEqual(len(deleted), 5)
        self.assertEqual([h["deleted"] for h in deleted].count(True), 1)


if __name__ == "__main__":
    unittest.main()
