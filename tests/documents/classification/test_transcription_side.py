"""The classification inside the transcription path: the response parser (absent keys -> None), HeaderBuilder
stamping the classification, and ClaudeTranscriber.pseudonymised_call (invented names, fake SDK client)."""
import datetime as dt
import json
import unittest

from documents.transcription.fake_sdk_client import FakeSdkClient, message
from papierkram.documents.archive.tag_catalog import TagCatalog
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_prompt import ClassificationPrompt
from papierkram.documents.classification.classification_stamp import ClassificationStamp
from papierkram.documents.intake.header_builder import HeaderBuilder
from papierkram.documents.pseudonym.placeholder import Placeholder as P
from papierkram.documents.pseudonym.pseudonym_terms import PseudonymTerms
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.errors import InvalidTranscriptionResponseError
from papierkram.documents.transcription.transcription_response_parser import TranscriptionResponseParser
from support.fake_transcriber import FakeTranscriber

from documents.classification.test_prompt import RULES

DAY = dt.date(2026, 12, 2)
ANSWER = {"transkript": "Text.", "datum": "2026-11-14", "absender": "Beispielwerke GmbH", "titel": "Brief",
          "kurzname": "Brief", "zusammenfassung": "Kurz.", "tags": [], "betrag_cent": None, "faellig": None,
          "frist": None, "frist_text": "", "handlungsbedarf": "", "referenzen": []}
KW = dict(seiten=1, quelle="api", modell="m", prompt_version=1, input_tokens=1, output_tokens=1)


def parse(extra: dict, rules=RULES):
    return TranscriptionResponseParser("a.pdf", rules).parse(json.dumps({**ANSWER, **extra}), **KW)


class ParserTest(unittest.TestCase):
    def test_classification_is_read_when_the_request_carries_rules(self):
        result = parse({"wichtigkeit": 7, "kategorie": "steuer/lohnsteuer"})
        self.assertEqual(result.classification, Classification(7, "steuer", "lohnsteuer"))

    def test_absent_keys_give_none(self):
        self.assertIsNone(parse({}).classification)

    def test_without_rules_the_keys_are_ignored(self):
        self.assertIsNone(parse({"wichtigkeit": 7, "kategorie": "steuer/lohnsteuer"}, rules=None).classification)

    def test_one_key_only_or_a_bad_value_is_refused(self):
        for extra in ({"wichtigkeit": 7}, {"kategorie": "steuer/lohnsteuer"},
                      {"wichtigkeit": 12, "kategorie": "steuer/lohnsteuer"},
                      {"wichtigkeit": 7, "kategorie": "steuer/weg"}):
            with self.subTest(extra=extra), self.assertRaises(InvalidTranscriptionResponseError):
                parse(extra)

    def test_header_answer_reads_it_too(self):
        data = {k: v for k, v in ANSWER.items() if k != "transkript"}
        data.update(wichtigkeit=5, kategorie="steuer/sonstiges")
        result = TranscriptionResponseParser("a.mailtext", RULES).parse_header(json.dumps(data), text="Text\n", **KW)
        self.assertEqual(result.classification, Classification(5, "steuer", "sonstiges"))


class HeaderBuilderTest(unittest.TestCase):
    def setUp(self):
        self.builder = HeaderBuilder(TagCatalog([]), DAY)
        self.base = self.builder.base("ab" * 32, "a.pdf", False)

    def test_transcribed_stamps_the_classification(self):
        result = FakeTranscriber.result(classification=Classification(8, "steuer", "lohnsteuer"))
        header = self.builder.transcribed(self.base, result).header
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie), (8, "steuer", "lohnsteuer"))
        self.assertEqual((header.einstufung.quelle, header.einstufung.modell, header.einstufung.datum),
                         ("api", result.modell, DAY))
        self.assertIsNone(header.einstufung.kosten_usd)
        self.assertEqual(header.classification_by_hand(), frozenset())

    def test_without_classification_nothing_is_set(self):
        header = self.builder.transcribed(self.base, FakeTranscriber.result()).header
        self.assertEqual((header.wichtigkeit, header.kategorie, header.einstufung), (None, "", None))

    def test_hand_values_of_the_base_stay(self):
        base = ClassificationStamp.hand(self.base, wichtigkeit=2)
        result = FakeTranscriber.result(classification=Classification(8, "steuer", "lohnsteuer"))
        header = self.builder.transcribed(base, result).header
        self.assertEqual((header.wichtigkeit, header.kategorie), (2, "steuer"))
        self.assertEqual(header.classification_by_hand(), {"wichtigkeit"})


class PseudonymisedCallTest(unittest.TestCase):
    def test_terms_leave_masked_and_the_answer_is_revealed_before_parse(self):
        terms = PseudonymTerms({P.FIRST_NAME: ("Tilda",), P.FAMILY_NAME: ("Beispielmann",)})
        client = FakeSdkClient(message({"echo": "[VORNAME-1] [NACHNAME-1]"}, model="claude-haiku-5-5"))
        transcriber = ClaudeTranscriber(client, "claude-haiku-5-5", pseudonymiser=Pseudonymiser(terms))
        prompt = ClassificationPrompt(RULES)
        params = prompt.build_params("claude-haiku-5-5", "Titel: Brief an Tilda Beispielmann", None)
        seen = []
        value, by, usage = transcriber.pseudonymised_call(
            "x", params, ClassificationPrompt.MAX_TOKENS, "again", lambda answer, answered_by, u: seen.append(answer) or answer)
        sent = json.dumps(client.calls[0], ensure_ascii=False).casefold()
        self.assertNotIn("tilda", sent)
        self.assertNotIn("beispielmann", sent)
        self.assertEqual(json.loads(value), {"echo": "Tilda Beispielmann"})
        self.assertEqual(seen, [value])
        self.assertEqual(by, "claude-haiku-5-5")
        self.assertGreater(usage.cost(), 0)

    def test_a_retry_of_the_same_params_masks_the_original_again(self):
        terms = PseudonymTerms({P.FIRST_NAME: ("Tilda",)})
        client = FakeSdkClient([message({"echo": "[VORNAME-1]"}), message({"echo": "[VORNAME-1]"})])
        transcriber = ClaudeTranscriber(client, "claude-haiku-5-5", pseudonymiser=Pseudonymiser(terms))
        params = ClassificationPrompt(RULES).build_params("claude-haiku-5-5", "Brief an Tilda", None)
        for _ in range(2):          # what ScanCallRetry does after a 429: the same params again
            value, _, _ = transcriber.pseudonymised_call("x", params, 100, "again", lambda a, b, u: a)
            self.assertEqual(json.loads(value), {"echo": "Tilda"})
        self.assertIn("Brief an Tilda", json.dumps(params, ensure_ascii=False))     # the caller's params unmasked
        self.assertEqual(json.dumps(client.calls[0], sort_keys=True), json.dumps(client.calls[1], sort_keys=True))
        self.assertNotIn("TEXT-", json.dumps(client.calls[1]))

    def test_broken_term_list_sends_nothing(self):
        client = FakeSdkClient(message({"x": 1}))
        transcriber = ClaudeTranscriber(client, "claude-haiku-5-5", pseudonymiser=Pseudonymiser(broken="kaputt"))
        params = ClassificationPrompt(RULES).build_params("claude-haiku-5-5", "Frage", None)
        with self.assertRaises(Exception):
            transcriber.pseudonymised_call("x", params, 100, "again", lambda a, b, u: a)
        self.assertEqual(client.calls, [])
