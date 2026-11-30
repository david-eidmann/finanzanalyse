"""'finanz dokumente mailtexte' end to end: a conversation becomes ONE document through one header call;
a known conversation costs nothing again (also when its bytes would differ); a grown one is one call and
the old document becomes its version; held-back conversations never reach a request (also through a
companion) and are stored only with --nur-zurueckgehaltene --lokal; shared mailboxes are in no document,
also not through a forward; --lokal stores the text; a removed conversation stays out, also grown;
a paid failure is not sent again; --limit takes the newest; --dry-run leaves nothing behind. Invented
mails and data only; no network (TranscriberFactory patched)."""
import datetime as dt
import email.utils
import json
from unittest import mock

from documents.mailsource.mails_case import MailsCase
from finanzanalyse.documents.intake.source_rules import SourceRules
from finanzanalyse.documents.mailtext.conversation_file import ConversationFile
from finanzanalyse.documents.transcription.errors import TranscriptionRefusedError
from finanzanalyse.documents.transcription.no_transcript import NoTranscript
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage
from finanzanalyse.mail.mail_context import MailContext
from finanzanalyse.mail.message_reader import MessageReader

GUNNAR = "Gunnar <gunnar@example.de>"
INSURER = "Beispiel Versicherung <service@versicherung-beispiel.example>"
INSURER_ADDR = "service@versicherung-beispiel.example"
CONTRACT = "Schriftwechsel Ihr Vertrag 4711.mailtext"
SHARED = "it@geteilt.example"


class MailtexteCase(MailsCase):
    def setUp(self):
        super().setUp()
        self.inbox: list[bytes] = []
        self.sent: list[bytes] = []

    @staticmethod
    def day(d: int, month: int = 11) -> str:
        return email.utils.format_datetime(dt.datetime(2026, month, d, 10, 0, tzinfo=dt.timezone.utc))

    def received(self, key: str, subject: str, sender: str, d: int, body: str, to: str = GUNNAR,
                 month: int = 11) -> None:
        self.inbox.append(self.mail(key, subject, sender, [], date=self.day(d, month), body=body, to=to))

    def wrote(self, key: str, subject: str, to: str, d: int, body: str, month: int = 11) -> None:
        self.sent.append(self.mail(key, subject, GUNNAR, [], date=self.day(d, month), body=body, to=to))

    def contract(self) -> None:
        """conversation 'Ihr Vertrag 4711': offer, Gunnar's answer, confirmation"""
        self.received("v1@versicherung.example", "Ihr Vertrag 4711", INSURER, 2,
                      "Sehr geehrter Herr Beispiel,\nanbei das Angebot zum Vertrag 4711.\nBeitrag 12,34 Euro.")
        self.wrote("v2@example.de", "AW: Ihr Vertrag 4711", INSURER_ADDR, 3,
                   "Guten Tag,\nich nehme das Angebot an.\nGruss Gunnar")
        self.received("v3@versicherung.example", "AW: Ihr Vertrag 4711", INSURER, 4,
                      "Sehr geehrter Herr Beispiel,\nwir bestätigen den Vertrag 4711 ab 01.12.2026.")

    def reindex(self) -> None:
        self.profile.write(self.profile.sent, *self.sent)
        self.index(*self.inbox)

    def texts(self, *argv, code: int = 0) -> dict:
        rc, out, err = self.finanz("dokumente", "mailtexte", *argv, "--json")
        self.assertEqual(rc, code, out + err)
        return json.loads(out)

    def stored_ids(self, data: dict) -> list[str]:
        return [f["id"] for f in data["dateien"] if f["status"] == "gespeichert"]

    def listed(self, reason: str) -> list[tuple]:
        return self.rows("SELECT name, kind, reason_text FROM document_not_filed WHERE reason = ? ORDER BY name",
                         (reason,))


class ConversationTest(MailtexteCase):
    def setUp(self):
        super().setUp()
        self.contract()
        self.reindex()

    def test_three_mails_one_request_one_document(self):
        data = self.texts()
        self.assertEqual(self.api_names(), [CONTRACT])
        request = self.api.requests[0]
        self.assertIsNotNone(request.extracted, "header-only: the reading text, never the bytes")
        [sha] = self.stored_ids(data)
        doc = self.store.find(sha)
        self.assertEqual(doc.original_path.suffix, ".mailtext")
        mails = ConversationFile.parse(doc.original_path.read_bytes())
        self.assertEqual([m.message_id for m in mails], ["v1@versicherung.example", "v2@example.de",
                                                         "v3@versicherung.example"])
        self.assertTrue(doc.text.endswith(request.extracted.text), "the transcript is the reading text")
        origins = doc.header.herkunft
        self.assertEqual([(o.art, o.message_id, o.anhang) for o in origins],
                         [("mail", m.message_id, "") for m in mails])
        self.assertEqual([o.datum for o in origins], [dt.date(2026, 11, d) for d in (2, 3, 4)])
        self.assertEqual(origins[1].absender, "Gunnar <gunnar@example.de>")
        self.assertEqual(origins[2].betreff, "AW: Ihr Vertrag 4711")
        self.assertTrue(origins[0].line().startswith("Mailtext vom 02.11.2026"))
        [row] = data["mailtexte"]["gespraeche"]
        self.assertEqual((row["mails"], row["zustand"], row["id"]), (3, "abgelegt", sha))
        self.assert_no_staging()

    def test_known_conversation_is_never_sent_again(self):
        self.texts()
        data = self.texts()
        self.assertEqual(len(self.api.requests), 1)
        self.assertEqual(data["mailtexte"]["anzahl"]["schon_im_archiv"], 1)
        self.assertEqual(data["mailtexte"]["gespraeche"], [])
        render = ConversationFile.render       # other bytes now: found by its message keys alone
        with mock.patch.object(ConversationFile, "render", side_effect=lambda mails: render(mails) + b"anders\n"):
            data = self.texts()
        self.assertEqual(len(self.api.requests), 1)
        self.assertEqual(data["mailtexte"]["anzahl"]["schon_im_archiv"], 1)
        self.assertEqual(len(self.indexed()), 1)
        self.assert_no_staging()

    def test_a_reply_makes_a_new_main_and_the_old_one_its_version(self):
        [old] = self.stored_ids(self.texts())
        self.received("v4@versicherung.example", "AW: Ihr Vertrag 4711", INSURER, 6,
                      "Sehr geehrter Herr Beispiel,\ndie Police folgt mit der Post.")
        self.reindex()
        data = self.texts()
        self.assertEqual(self.api_names(), [CONTRACT, CONTRACT])
        [new] = self.stored_ids(data)
        self.assertEqual(self.sidecar(old).header.fassung_von, new)
        self.assertEqual(self.sidecar(new).header.fassung_von, "")
        [link] = data["mailtexte"]["fassungen"]
        self.assertEqual((link["hauptdokument"], link["fassung"], link["grund"]),
                         (new, old, "Schriftwechsel fortgesetzt"))
        self.assertEqual(data["mailtexte"]["anzahl"]["gewachsen"], 1)
        data = self.texts()                      # third run: nothing to do
        self.assertEqual(len(self.api.requests), 2)
        self.assertEqual((data["mailtexte"]["fassungen"], data["mailtexte"]["hinweise"]), ([], []))
        self.assertEqual(sorted(self.indexed()), sorted([old, new]))

    def test_paid_failure_is_listed_and_not_sent_again(self):
        error = TranscriptionRefusedError(f"{CONTRACT}: abgelehnt (erfunden)")
        self.api.results[CONTRACT] = error.with_usage(TranscriptionUsage("claude-sonnet-5-5", 4000, 200))
        data = self.texts(code=1)
        self.assertEqual(data["mailtexte"]["gespraeche"][0]["zustand"], "gescheitert")
        self.assertEqual(self.indexed(), [])
        [row] = self.rows("SELECT name, reason FROM document_not_filed")
        self.assertEqual(row, (CONTRACT, "api_fehler"))
        self.texts(code=1)
        self.assertEqual(len(self.api.requests), 1, "paid once: not sent again without --nochmal")
        del self.api.results[CONTRACT]
        self.texts("--nochmal")
        self.assertEqual(len(self.api.requests), 2)
        self.assertEqual(len(self.indexed()), 1)

    def test_dry_run_sends_and_stores_nothing(self):
        before = self.tree()
        rc, out, err = self.finanz("dokumente", "mailtexte", "--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("„Ihr Vertrag 4711“  3 Mail(s)", out)
        self.assertIn("-> neu", out)
        self.assertIn("Kosten der Gespräche: geschätzt", out)
        data = self.texts("--dry-run")
        [row] = data["mailtexte"]["gespraeche"]
        self.assertEqual((row["zustand"], row["mails"], row["message_ids"]),
                         ("neu", 3, ["v1@versicherung.example", "v2@example.de", "v3@versicherung.example"]))
        self.assertGreater(row["zeichen"], 0)
        self.assertIsNotNone(row["geschaetzt_usd"])
        self.assertEqual((self.api.requests, self.indexed()), ([], []))
        self.assertEqual(self.tree(), before)
        self.assert_no_staging()


class SharedMailboxTest(MailtexteCase):
    def test_a_mail_to_a_shared_mailbox_is_in_no_document(self):
        self.contract()
        self.received("v9@versicherung.example", "AW: Ihr Vertrag 4711", INSURER, 5,
                      "Interne Weiterleitung GEHEIM-MARKE", to=f"Team <{SHARED}>")
        self.reindex()
        with mock.patch.object(SourceRules, "load", return_value=SourceRules(excluded_addresses=(SHARED,))):
            data = self.texts()
        [request] = self.api.requests
        self.assertNotIn("GEHEIM-MARKE", request.extracted.text)
        [sha] = self.stored_ids(data)
        stored = self.store.find(sha).original_path.read_bytes()
        self.assertNotIn(b"GEHEIM-MARKE", stored)
        self.assertEqual(len(self.sidecar(sha).header.herkunft), 3)
        self.assertEqual(data["mailtexte"]["auswahl"]["adresse_ausgeschlossen"], 1)


class HoldBackTest(MailtexteCase):
    def setUp(self):
        super().setUp()
        self.contract()
        self.received("l1@arbeitgeber.example", "Lohnabrechnung Oktober", "Personal <buero@arbeitgeber-beispiel.example>",
                      7, "Ihre Abrechnung liegt bei.")
        self.wrote("k1@example.de", "Vertrag Wohnung", "Kanzlei <post@kanzlei-beispiel.example>", 8,
                   "Bitte prüfen Sie den Vertrag.")
        # the shop's mail is no seed (marketing sender) - Gunnar's answer is: the shop's mail is a companion
        self.received("s1@shop.example", "Rechnung 555", "Shop <info@shop-beispiel.example>", 9, "Ihre Rechnung.")
        self.wrote("s2@example.de", "AW: Rechnung 555", "info@shop-beispiel.example", 10, "Der Betrag stimmt nicht.")
        self.reindex()

    def test_held_back_conversations_never_reach_a_request(self):
        shop = self.mail_id("s1@shop.example")
        data = self.texts("--ohne-absender", "kanzlei-beispiel", "--ohne-id", str(shop))
        self.assertEqual(self.api_names(), [CONTRACT])
        self.assertEqual(len(self.indexed()), 1)
        held = {(h["griff"], h["muster"], h["herkunft"]): h["mails"] for h in data["mailtexte"]["zurueckgehalten"]}
        self.assertEqual(held, {("betreff", "*lohn*", "regeln"): 1, ("absender", "kanzlei-beispiel", "aufruf"): 1,
                                ("id", str(shop), "aufruf"): 2})          # a hit on the companion holds both
        listed = self.listed("zurueckgehalten")
        self.assertEqual([r[:2] for r in listed], [("Schriftwechsel Lohnabrechnung Oktober.mailtext", "ausgelassen"),
                                                   ("Schriftwechsel Rechnung 555.mailtext", "ausgelassen"),
                                                   ("Schriftwechsel Vertrag Wohnung.mailtext", "ausgelassen")])
        self.assertIn("'*lohn*'", listed[0][2])
        data = self.texts("--dry-run", "--ohne-konto", "imap.example")
        griffs = sorted(h["griff"] for h in data["mailtexte"]["zurueckgehalten"])
        self.assertEqual(griffs, ["betreff", "konto", "konto", "konto"])     # the rules file is asked first
        self.assertEqual(len(self.api.requests), 1)

    def test_held_back_ones_only_locally_and_only_with_lokal(self):
        with mock.patch.object(MailContext, "open_index", side_effect=AssertionError("index opened")) as opened, \
                mock.patch.object(MessageReader, "read", side_effect=AssertionError("mail read")) as read:
            rc, out, err = self.finanz("dokumente", "mailtexte", "--nur-zurueckgehaltene")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("nur mit --lokal", out + err)
        self.assertFalse(opened.called or read.called)
        args = ("--ohne-absender", "kanzlei-beispiel", "--ohne-absender", "shop-beispiel")
        data = self.texts("--nur-zurueckgehaltene", "--lokal", *args)
        self.assertEqual(self.api.requests, [])
        stored = self.stored_ids(data)
        self.assertEqual(len(stored), 3)
        names = sorted(self.store.find(s).header.original for s in stored)
        self.assertEqual(names, ["Schriftwechsel Lohnabrechnung Oktober.mailtext", "Schriftwechsel Rechnung 555.mailtext",
                                 "Schriftwechsel Vertrag Wohnung.mailtext"])
        self.assertTrue(all(self.sidecar(s).header.nur_lokal for s in stored))
        data = self.texts(*args)                 # the free one goes to the API; the held ones stay off the list
        self.assertEqual(self.api_names(), [CONTRACT])
        self.assertTrue(all(h["im_archiv"] for h in data["mailtexte"]["zurueckgehalten"]))
        self.assertEqual(self.listed("zurueckgehalten"), [])


class RegroupedTest(MailtexteCase):
    def build(self, status: str) -> None:
        """two archived conversations of one key, split by a mail without reply prefix (c); status 0009 =
        c deleted in Thunderbird - the rest joins into one conversation of archived mails only"""
        self.inbox, self.sent = [], []
        self.received("a@versicherung.example", "Ihr Vertrag 4711", INSURER, 2, "Angebot zum Vertrag 4711.")
        self.wrote("b@example.de", "AW: Ihr Vertrag 4711", INSURER_ADDR, 3, "Ich nehme an.")
        self.inbox.append(self.mail("c@versicherung.example", "Ihr Vertrag 4711", INSURER, [], date=self.day(10),
                                    status=status, body="Ihre Police zum Vertrag 4711 liegt bei."))
        self.wrote("d@example.de", "AW: Ihr Vertrag 4711", INSURER_ADDR, 11, "Danke, erhalten.")
        self.reindex()

    def test_a_regrouping_without_a_new_mail_is_not_paid_again(self):
        self.build("0001")
        first = sorted(self.stored_ids(self.texts()))
        self.assertEqual(len(self.api.requests), 2)
        self.build("0009")
        data = self.texts()
        self.assertEqual(len(self.api.requests), 2, "every mail is archived: nothing to send")
        self.assertEqual((data["mailtexte"]["anzahl"]["schon_im_archiv"], data["mailtexte"]["gespraeche"]), (1, []))
        self.assertEqual(sorted(self.indexed()), first)
        self.assertEqual([self.sidecar(s).header.fassung_von for s in first], ["", ""], "both stay as they are")
        self.received("e@versicherung.example", "AW: Ihr Vertrag 4711", INSURER, 12, "Die Police gilt ab Dezember.")
        self.reindex()                           # a really new mail: grown, one call
        self.texts()
        self.assertEqual(len(self.api.requests), 3)


class SharedMailboxHoldTest(MailtexteCase):
    def test_a_forward_of_a_shared_mailbox_mail_is_neither_sent_nor_archived(self):
        """end to end through the planner: Gunnar forwards a mail of a shared mailbox to his tax office -
        the forward (other counterpart, the shared mail's text in its body) is held with handle 'adresse'
        and stays out also with --nur-zurueckgehaltene --lokal, while another held one is stored locally"""
        self.received("x1@versicherung.example", "Ihr Vertrag 4712", INSURER, 2, "Angebot GEHEIM-MARKE",
                      to=f"Team <{SHARED}>")
        self.wrote("x2@example.de", "WG: Ihr Vertrag 4712", "Steuer <post@steuer-beispiel.example>", 3,
                   "zur Info\n> Angebot GEHEIM-MARKE")
        self.received("l1@arbeitgeber.example", "Lohnabrechnung Oktober", "Personal <buero@arbeitgeber-beispiel.example>",
                      7, "Ihre Abrechnung liegt bei.")
        self.reindex()
        forward = "Schriftwechsel WG Ihr Vertrag 4712.mailtext"
        with mock.patch.object(SourceRules, "load", return_value=SourceRules(excluded_addresses=(SHARED,))):
            data = self.texts("--nur-zurueckgehaltene", "--lokal")
            self.assertEqual(self.api.requests, [])
            names = [self.store.find(s).header.original for s in self.stored_ids(data)]
            self.assertEqual(names, ["Schriftwechsel Lohnabrechnung Oktober.mailtext"])
            held = {h["griff"]: h for h in data["mailtexte"]["zurueckgehalten"]}
            self.assertEqual((held["adresse"]["muster"], held["adresse"]["gleicher_betreff"]),
                             (SHARED, "ihr vertrag 4712"))
            [entry] = self.listed("zurueckgehalten")
            self.assertIn("nie archiviert", entry[2])
            self.texts()                         # a normal run: nothing of it goes to the API either
        self.assertEqual(self.api.requests, [])
        for sha in self.indexed():
            self.assertNotIn(b"GEHEIM-MARKE", self.store.find(sha).original_path.read_bytes())


class LocalTextTest(MailtexteCase):
    def test_lokal_stores_the_conversation_with_its_text(self):
        self.contract()
        self.reindex()
        [sha] = self.stored_ids(self.texts("--lokal"))
        self.assertEqual(self.api.requests, [])
        header = self.sidecar(sha).header
        self.assertTrue(header.nur_lokal)
        self.assertEqual(header.transkription.quelle, "lokal")
        self.assertFalse(NoTranscript.is_marker(header.transkription.modell or ""), header.transkription.modell)
        self.assertIn("wir bestätigen den Vertrag 4711", self.sidecar(sha).text)


class RemovedConversationTest(MailtexteCase):
    def test_a_removed_conversation_does_not_come_back_also_when_it_grows(self):
        self.contract()
        self.reindex()
        [sha] = self.stored_ids(self.texts())
        rc, out, err = self.finanz("dokumente", "entfernen", sha[:8], "--ja", "--grund", "kein Papierkram")
        self.assertEqual(rc, 0, out + err)
        data = self.texts()                      # unchanged: same mails
        self.assertEqual(data["mailtexte"]["anzahl"]["entfernt"], 1)
        self.received("v4@versicherung.example", "AW: Ihr Vertrag 4711", INSURER, 6, "Die Police folgt.")
        self.reindex()
        data = self.texts()                      # grown by a mail: still out
        self.assertEqual(len(self.api.requests), 1)
        self.assertEqual((self.indexed(), data["mailtexte"]["gespraeche"]), ([], []))
        self.assertEqual(data["mailtexte"]["anzahl"]["entfernt"], 1)
        [entry] = self.listed("entfernt")
        self.assertEqual(entry[0], CONTRACT)
        self.assertIn(f"--wiederzulassen {sha[:8]}", entry[2])
        self.texts("--lokal")                    # not locally either
        self.assertEqual(self.indexed(), [])
        rc, out, err = self.finanz("dokumente", "entfernen", "--wiederzulassen", sha[:8])
        self.assertEqual(rc, 0, out + err)
        data = self.texts()                      # re-admitted: the grown conversation goes in
        self.assertEqual(len(self.api.requests), 2)
        self.assertEqual(len(self.stored_ids(data)), 1)
        self.assertEqual(self.listed("entfernt"), [])


class BankTalkTest(MailtexteCase):
    def test_a_conversation_about_a_statement_is_refused_by_the_bank_rule(self):
        """today's behaviour (fail closed): the look-alike rule (StatementSuspicion) judges the whole reading
        text and the made-up file name - ordinary correspondence about an account is refused as
        'bankunterlage' and goes in only with --lokal (with its text)"""
        bank = "Beispielbank <service@beispielbank.example>"
        self.received("b1@beispielbank.example", "Frage zur Abbuchung 42", bank, 2,
                      "Sehr geehrter Herr Beispiel,\nauf Ihrem Kontoauszug vom 03.11.2026 (Konto DE89 3704 0044 "
                      "0532 0130 00) ist die Abbuchung doppelt, der Saldo wird korrigiert.")
        self.wrote("g1@example.de", "AW: Frage zur Abbuchung 42", "service@beispielbank.example", 3, "Danke.")
        self.reindex()
        data = self.texts(code=1)
        self.assertEqual(self.api.requests, [])
        [row] = data["mailtexte"]["gespraeche"]
        self.assertIn("sieht nach einem Kontoauszug aus (Textebene", row["grund"])
        self.assertEqual([r[:1] for r in self.listed("bankunterlage")], [("Schriftwechsel Frage zur Abbuchung 42.mailtext",)])
        [sha] = self.stored_ids(self.texts("--lokal"))
        self.assertIn("Abbuchung doppelt", self.sidecar(sha).text)


class LimitTest(MailtexteCase):
    def test_limit_takes_the_newest_and_leaves_the_others_alone(self):
        for n, d in ((1, 3), (2, 5), (3, 7)):
            self.received(f"p{n}@versicherung.example", f"Ihr Vertrag 10{n}", INSURER, d, f"Vertrag 10{n} anbei.")
        self.reindex()
        data = self.texts("--limit", "1")
        self.assertEqual(self.api_names(), ["Schriftwechsel Ihr Vertrag 103.mailtext"])
        self.assertEqual(data["mailtexte"]["anzahl"]["spaeter"], 2)
        self.assertEqual(len(data["mailtexte"]["gespraeche"]), 1)
        self.assertEqual(self.rows("SELECT name FROM document_not_filed"), [])
        self.assert_no_staging()
