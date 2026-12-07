"""'dokumente mails': what Gunnar holds back - attachments by name (--ohne-anhang / --nur-anhang, listed
as 'zurueckgehalten') and shared mailboxes ([mail] ohne_adresse: nothing read, stored or sent, also with
--lokal). Invented mails and data only; no network."""
import io
import zipfile
from unittest import mock

from documents.mailsource.mails_case import MailsCase
from papierkram.documents.intake.intake_error import IntakeError
from papierkram.documents.intake.source_rules import SourceRules

GEN = "Beispiel Versicherung <service@versicherung-beispiel.example>"
SHARED = "it@shared.example"


class HeldBackAttachmentsTest(MailsCase):
    def setUp(self):
        super().setUp()
        self.index(self.mail("h1@example.de", "Ihre Unterlagen", GEN,
                             [self.attachment("IMG_0001.pdf", self.pdf_bytes("i.pdf")),
                              self.attachment("Rechnung.pdf", self.pdf_bytes("r.pdf"))]))

    def listed(self) -> list[tuple]:
        return self.rows("SELECT name, kind, reason, reason_text FROM document_not_filed")

    def test_ohne_anhang_leaves_the_match_out_and_lists_it(self):
        data = self.mails_json("--ohne-anhang", "img_00*")
        self.assertEqual(self.names(data, "gespeichert"), ["Rechnung.pdf"])
        self.assertEqual(self.api_names(), ["Rechnung.pdf"], "the held-back attachment never reaches a request")
        self.assertEqual(len(self.indexed()), 1)
        group = "zurückgehalten (--ohne-anhang/--nur-anhang)"
        self.assertEqual(data["mails"]["anhaenge_ausgelassen"], {group: 1})
        [row] = self.listed()
        self.assertEqual(row[:3], ("IMG_0001.pdf", "ausgelassen", "zurueckgehalten"))
        self.assertIn("--ohne-anhang img_00*", row[3])
        self.assert_no_staging()

    def test_nur_anhang_takes_exactly_the_complement(self):
        self.mails_json("--ohne-anhang", "IMG_00*")
        data = self.mails_json("--nur-anhang", "IMG_00*")
        self.assertEqual(self.names(data, "gespeichert"), ["IMG_0001.pdf"])
        self.assertEqual(self.api_names(), ["Rechnung.pdf", "IMG_0001.pdf"])
        self.assertEqual(len(self.indexed()), 2)
        [row] = [r for r in self.listed() if r[0] == "Rechnung.pdf"]
        self.assertEqual(row[2], "zurueckgehalten")
        self.assertIn("--nur-anhang IMG_00*: nicht gewählt", row[3])

    def test_both_flags_together_fail_before_anything_is_read(self):
        code, out, err = self.mails("--ohne-anhang", "a*", "--nur-anhang", "b*")
        self.assertEqual(code, 1, out + err)
        self.assertIn("schließen sich aus", out + err)
        self.assertEqual(self.api.requests, [])
        self.assert_no_staging()

    def test_a_mail_whose_attachments_are_all_held_back_is_not_read(self):
        data = self.mails_json("--ohne-anhang", "*.pdf")
        self.assertEqual((data["mails"]["mails_gelesen"], data["mails"]["mails_ohne_passenden_anhang"]), (0, 1))
        self.assertEqual(self.api.requests, [])
        self.assertEqual(sorted(r[0] for r in self.listed()), ["IMG_0001.pdf", "Rechnung.pdf"])


class ZipAttachmentTest(MailsCase):
    def setUp(self):
        super().setUp()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr("Lohnabrechnung.pdf", self.pdf_bytes("l.pdf", "Erfundene Abrechnung"))
        self.index(self.mail("z1@example.de", "Ihre Rechnung Archiv", GEN,
                             [self.attachment("Unterlagen.zip", buffer.getvalue(), "application/zip"),
                              self.attachment("Rechnung.pdf", self.pdf_bytes("r.pdf"))]))

    def listed(self) -> dict:
        return {r[0]: r[1:] for r in self.rows("SELECT name, reason, reason_text FROM document_not_filed")}

    def test_ohne_anhang_holds_a_zip_back_whole(self):
        self.mails_json("--ohne-anhang", "*lohn*")
        self.assertEqual(self.api_names(), ["Rechnung.pdf"], "no member of the ZIP is sent")
        self.assertEqual(self.listed()["Unterlagen.zip"][0], "zurueckgehalten")
        self.assertIn("ZIP-Inhalt nicht prüfbar", self.listed()["Unterlagen.zip"][1])

    def test_nur_anhang_takes_a_zip_only_by_its_own_name(self):
        self.mails_json("--nur-anhang", "rechnung*")
        self.assertEqual(self.api_names(), ["Rechnung.pdf"])
        self.assertEqual(self.listed()["Unterlagen.zip"][0], "zurueckgehalten")
        self.mails_json("--nur-anhang", "unterlagen*")
        self.assertEqual(self.api_names(), ["Rechnung.pdf", "Lohnabrechnung.pdf"], "chosen by name: all members")


class SharedMailboxTest(MailsCase):
    def setUp(self):
        super().setUp()
        self.index(
            self.mail("s1@example.de", "Ihre Rechnung von der IT", f"IT <{SHARED}>",
                      [self.attachment("von_it.pdf", self.pdf_bytes("v.pdf"))]),
            self.mail("s2@example.de", "Ihre Rechnung an die IT", GEN,
                      [self.attachment("an_it.pdf", self.pdf_bytes("a.pdf"))], to=f"Gunnar <g@example.de>, {SHARED}"),
            self.mail("s3@example.de", "Ihre Rechnung privat", GEN, [self.attachment("privat.pdf", self.pdf_bytes("p.pdf"))]))
        self.rules = SourceRules(excluded_addresses=(SHARED,))

    def run_with_rules(self, *argv):
        with mock.patch.object(SourceRules, "load", return_value=self.rules):
            return self.mails_json(*argv)

    def check(self, *argv):
        data = self.run_with_rules(*argv)
        self.assertEqual(self.names(data), ["privat.pdf"])
        self.assertEqual(data["mails"]["mails_adresse_ausgeschlossen"], 2)
        self.assertEqual(data["mails"]["mails_gelesen"], 1)
        self.assertEqual({r.file_name for r in (*self.api.requests, *self.local.requests)}, {"privat.pdf"})
        listed = {r[0]: r[1:] for r in self.rows("SELECT name, kind, reason FROM document_not_filed")}
        self.assertEqual(listed["von_it.pdf"], ("ausgelassen", "absender"))
        self.assertEqual(listed["an_it.pdf"], ("ausgelassen", "absender"))
        text = [r[0] for r in self.rows("SELECT reason_text FROM document_not_filed WHERE name = 'an_it.pdf'")]
        self.assertIn(SHARED, text[0])
        self.assertEqual(len(self.indexed()), 1)

    def test_sent_and_received_mails_are_left_out(self):
        self.check()

    def test_also_with_lokal(self):
        self.check("--lokal")

    def test_also_with_ids(self):
        ids = [str(self.mail_id(k)) for k in ("s1@example.de", "s2@example.de")]
        data = self.run_with_rules("--ids", *ids)
        self.assertEqual(self.names(data), [])
        self.assertEqual(data["mails"]["mails_adresse_ausgeschlossen"], 2)
        self.assertEqual(self.api.requests, [])
        self.assertEqual(self.indexed(), [])

    def test_the_text_says_so(self):
        with mock.patch.object(SourceRules, "load", return_value=self.rules):
            _, out, _ = self.mails("--dry-run")
        self.assertIn("2 Mail(s) von oder an gemeinsame Postfächer", out)

    def test_rules_file_without_the_key_fails_closed(self):
        data = {"mail": {"ohne_absender": []}, "ordner": {"bankunterlagen": ["b"], "bankunterlagen_gemischt": [],
                                                          "ausschluss": []},
                "freigabe": {"bankunterlagen_sha256": []}}
        with self.assertRaisesRegex(IntakeError, r"\[mail\] ohne_adresse fehlt"):
            SourceRules.from_data(data)
        with self.assertRaisesRegex(IntakeError, r"\[mail\] ohne_adresse: Liste von Texten"):
            SourceRules.from_data({**data, "mail": {"ohne_absender": [], "ohne_adresse": "it@x"}})
        self.assertEqual(SourceRules.from_data({**data, "mail": {"ohne_absender": [], "ohne_adresse": ["A@x"], "ohne_ordner": []}})
                         .excluded_addresses, ("A@x",))
