"""'papierkram dokumente mailtexte' with Gunnar's private name list (settings.toml [privat], --ohne-inhalt):
a first name next to the family name is local without a call; a bare first name costs ONE classification
call on excerpts (FakeTranscriber.classify_names) - nicht_familie sends normally, familie / unklar / a
failed call keep it local; the verdict is remembered per content (a grown conversation asks again);
--dry-run asks nothing ('offen'); --nur-einordnen asks but stores nothing; a forward of a local
conversation is local too; no excerpt in the output, the list 'nicht aufgenommen' or the log. Invented
names only (Tilda Beispielmann); no network."""
from documents.mailsource.test_mailtexte_command import INSURER, MailtexteCase
from papierkram.documents.transcription.errors import ApiCallError, TranscriptionRefusedError
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage

SUBJECT = "Ihr Vertrag 4711"
NAME = f"Schriftwechsel {SUBJECT}.mailtext"
CERTAIN = "Sehr geehrter Herr Beispiel,\nversichert ist Tilda Beispielmann ab dem 01.12.2026.\nBeitrag 12,34 Euro."
BARE_LINE = "Ihre Ansprechpartnerin Tilda erreichen Sie unter 0000-111."
BARE = f"Sehr geehrter Herr Beispiel,\nanbei das Angebot.\n{BARE_LINE}"


class PrivateNamesCase(MailtexteCase):
    def setUp(self):
        super().setUp()
        self.settings_lines('[privat]\nnur_lokal = ["Tilda"]\nfamilienname = "Beispielmann"\n')

    def settings_lines(self, text: str) -> None:
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + ("\n" + text).encode())

    def conversation(self, body: str, key: str = "t1@versicherung.example", d: int = 2,
                     subject: str = SUBJECT) -> None:
        self.received(key, subject, INSURER, d, body)
        self.reindex()

    def local_doc(self, data: dict):
        [sha] = self.stored_ids(data)
        self.assertTrue(self.sidecar(sha).header.nur_lokal)
        return self.store.find(sha)

    def names_block(self, data: dict) -> dict:
        return data["mailtexte"]["nur_lokal_wegen_name"]

    def log_text(self) -> str:
        return "".join(p.read_text(encoding="utf-8", errors="replace") for p in self.data.rglob("papierkram.log*"))


class CertainTest(PrivateNamesCase):
    def test_first_name_next_to_the_family_name_is_local_without_a_call(self):
        self.conversation(CERTAIN)
        data = self.texts()
        self.assertEqual((self.api.questions, self.api.requests), ([], []))
        doc = self.local_doc(data)
        self.assertIn("ab dem 01.12.2026", doc.text, "the full text in the sidecar")
        [entry] = self.names_block(data)["sicher"]
        self.assertEqual((entry["muster"], entry["herkunft"], entry["einordnung"]), ("Tilda", "einstellungen", None))
        self.assertEqual(data["mailtexte"]["einordnung"]["aufrufe"], 0)

    def test_a_forward_of_a_local_conversation_is_local_too(self):
        self.received("t1@versicherung.example", SUBJECT, INSURER, 2, CERTAIN)
        self.wrote("t2@example.de", f"WG: {SUBJECT}", "Steuer <post@steuer-beispiel.example>", 3, "zur Info, Gunnar")
        self.reindex()
        data = self.texts()
        self.assertEqual((self.api.questions, self.api.requests), ([], []))
        stored = self.stored_ids(data)
        self.assertEqual(len(stored), 2)
        self.assertTrue(all(self.sidecar(s).header.nur_lokal for s in stored))
        through = sorted(e["gleicher_betreff"] or "" for e in self.names_block(data)["sicher"])
        self.assertEqual(through, ["", SUBJECT.casefold()], "the forward is local through the same subject")


class AmbiguousTest(PrivateNamesCase):
    def test_not_family_goes_the_normal_way_after_one_call_on_excerpts(self):
        self.api.verdicts["Tilda"] = "nicht_familie"
        self.conversation(BARE)
        data = self.texts()
        [question] = self.api.questions
        self.assertEqual((question.first_names, question.family_name, question.subject), (("Tilda",), "Beispielmann",
                                                                                          SUBJECT))
        self.assertTrue(any(BARE_LINE in e for e in question.excerpts))
        self.assertFalse(any("Herr Beispiel" in e and "Beitrag" in e for e in question.excerpts))
        self.assertEqual(self.api_names(), [NAME])
        [sha] = self.stored_ids(data)
        self.assertFalse(self.sidecar(sha).header.nur_lokal)
        [cleared] = data["mailtexte"]["freigegeben_nach_einordnung"]
        self.assertEqual((cleared["muster"], cleared["vorname"]), ("Tilda", "Tilda"))
        einordnung = data["mailtexte"]["einordnung"]
        self.assertEqual(einordnung["aufrufe"], 1)
        self.assertGreater(float(einordnung["kosten_usd"]), 0)

    def test_family_and_unclear_stay_local(self):
        for verdict in ("familie", "unklar"):
            with self.subTest(verdict):
                self.api.verdicts["Tilda"] = verdict
                self.conversation(BARE, key=f"{verdict}@versicherung.example", subject=f"Ihr Vertrag {verdict}")
                data = self.texts()
                self.assertEqual(self.api.requests, [])
                self.local_doc(data)
                [entry] = self.names_block(data)["eingeordnet"]
                self.assertEqual(entry["einordnung"], verdict)

    def test_a_failed_or_refused_call_keeps_it_local(self):
        refused = TranscriptionRefusedError("Einordnung 1: abgelehnt (erfunden)").with_usage(
            TranscriptionUsage("claude-sonnet-5-5", 1000, 10))
        for number, error in enumerate((ApiCallError("Einordnung 1: kaputt (erfunden)", status=400), refused)):
            with self.subTest(type(error).__name__):
                self.api.verdicts["Tilda"] = error
                self.conversation(BARE, key=f"f{number}@versicherung.example", subject=f"Ihr Vertrag 80{number}")
                data = self.texts()
                self.assertEqual(self.api.requests, [])
                self.local_doc(data)
                [entry] = self.names_block(data)["eingeordnet"]
                self.assertEqual(entry["einordnung"], "fehler")
        self.assertEqual(len(self.api.questions), 2, "one question per run, the archived one is not read again")

    def test_preview_asks_nothing_and_shows_it_open(self):
        self.conversation(BARE)
        data = self.texts("--dry-run")
        self.assertEqual((self.api.questions, self.api.requests), ([], []))
        [entry] = self.names_block(data)["offen"]
        self.assertEqual((entry["muster"], entry["einordnung"]), ("Tilda", "offen"))
        self.assertGreater(float(data["mailtexte"]["einordnung"]["geschaetzt_offen_usd"]), 0)
        self.assertEqual(self.indexed(), [])

    def test_verdict_is_remembered_and_a_grown_conversation_asks_again(self):
        self.api.verdicts["Tilda"] = "nicht_familie"
        self.conversation(BARE)
        data = self.texts("--nur-einordnen")             # asks, stores nothing
        self.assertEqual(len(self.api.questions), 1)
        self.assertEqual((self.api.requests, self.indexed()), ([], []))
        self.assertTrue(data["mailtexte"]["einordnung"]["nur_einordnen"])
        data = self.texts("--dry-run")                   # the preview knows the verdict
        self.assertEqual(self.names_block(data)["offen"], [])
        self.texts()                                     # the real run: no second question
        self.assertEqual(len(self.api.questions), 1)
        self.assertEqual(self.api_names(), [NAME])
        self.received("t9@versicherung.example", f"AW: {SUBJECT}", INSURER, 5,
                      "Sehr geehrter Herr Beispiel,\ndie Police folgt.")
        self.reindex()
        self.texts()                                     # grown: other content, asked again
        self.assertEqual(len(self.api.questions), 2)

    def test_ohne_inhalt_works_like_the_settings_list(self):
        self.conversation("Sehr geehrter Herr Beispiel,\nbetrifft Kanzlei Musterhaft, Akte 7.")
        data = self.texts("--ohne-inhalt", "Musterhaft")
        [question] = self.api.questions                  # no family name next to it: one call, default 'unklar'
        self.assertEqual(question.first_names, ("Musterhaft",))
        self.assertEqual(self.api.requests, [])
        self.local_doc(data)
        [entry] = self.names_block(data)["eingeordnet"]
        self.assertEqual((entry["muster"], entry["herkunft"]), ("Musterhaft", "aufruf"))

    def test_excerpts_appear_in_no_output_list_or_log(self):
        self.api.verdicts["Tilda"] = "familie"
        self.conversation(BARE)
        rc, out, err = self.cli("dokumente", "mailtexte")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.api.questions), 1)
        self.assertIn("Tilda", out)
        self.assertNotIn(BARE_LINE, out + err)
        self.assertNotIn("0000-111", self.log_text())
        for row in self.rows("SELECT reason_text FROM document_not_filed"):
            self.assertNotIn("0000-111", row[0] or "")
        self.received("t2@versicherung.example", "Ihr Vertrag 999", INSURER, 9, BARE)
        self.reindex()
        rc, out, err = self.cli("dokumente", "mailtexte", "--json")
        self.assertNotIn("0000-111", out + err)


class UncheckedTest(PrivateNamesCase):
    def test_a_conversation_unreadable_for_the_check_never_goes_to_the_api(self):
        """fail closed: the check could not read it, the stager can (a passing error) - local, not sent"""
        from unittest import mock
        from papierkram.documents.mailsource.conversation_reader import ConversationReader
        from papierkram.documents.mailsource.mail_source_error import MailSourceError
        self.conversation("Sehr geehrter Herr Beispiel,\nanbei der Vertrag.")   # its content is never judged
        real, calls = ConversationReader.mail, []

        def first_read_fails(reader, member):
            calls.append(member.entry.id)
            if len(calls) == 1:
                raise MailSourceError("Mail: gerade nicht lesbar (erfunden)")
            return real(reader, member)
        with mock.patch.object(ConversationReader, "mail", first_read_fails):
            data = self.texts()
        self.assertEqual((self.api.questions, self.api.requests), ([], []))
        self.local_doc(data)
        [entry] = self.names_block(data)["ungeprueft"]
        self.assertEqual(entry["einordnung"], "nicht_lesbar")


class NoHitTest(PrivateNamesCase):
    def test_no_listed_name_no_call(self):
        self.contract()
        self.reindex()
        data = self.texts()
        self.assertEqual(self.api.questions, [])
        self.assertEqual(len(self.api.requests), 1)
        self.assertEqual(data["mailtexte"]["anzahl"]["nur_lokal_wegen_name"], 0)
