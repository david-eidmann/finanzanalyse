"""ClaudeTranscriber.classify_names against a fake SDK client: the request (one text block of excerpts,
json-schema answer, effort, max_tokens, refusal fallback), the verdict with its usage, and refusal /
unusable answers as TranscriptionErrors carrying the usage; the stack forwards the call. No network."""
import json

from documents.transcription.fake_sdk_client import FakeSdkClient, message
from finanzanalyse.documents.intake.retrying_transcriber import RetryingTranscriber
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.errors import (InvalidTranscriptionResponseError, TranscriptionError,
                                                          TranscriptionRefusedError)
from finanzanalyse.documents.transcription.name_prompt import NamePrompt
from finanzanalyse.documents.transcription.name_question import NameQuestion
from finanzanalyse.documents.transcription.ranged_transcriber import RangedTranscriber
from finanzanalyse.documents.transcription.secret_scrubber import SecretScrubber
from finanzanalyse.documents.transcription.transcriber import Transcriber
from support.fake_transcriber import FakeTranscriber
from support.scratch_dirs import TempDirTestCase

EXCERPT = "Ihre Ansprechpartnerin Tilda erreichen Sie unter 0000-111."
QUESTION = NameQuestion(label="Einordnung 1", excerpts=(EXCERPT,), subject="Ihr Vertrag 4711",
                        parties=("Beispiel Versicherung",), first_names=("Tilda",), family_name="Beispielmann")


class ClaudeNameClassificationTest(TempDirTestCase):
    def transcriber(self, outcome) -> ClaudeTranscriber:
        self.client = FakeSdkClient(outcome)
        return ClaudeTranscriber(self.client, "claude-sonnet-5-5", scrubber=SecretScrubber("sk-ant-erfunden-0000"))

    def test_params_shape(self):
        params = self.transcriber(None).build_name_params(QUESTION, "claude-sonnet-5-5")
        self.assertEqual(params["model"], "claude-sonnet-5-5")
        self.assertEqual(params["max_tokens"], NamePrompt.MAX_TOKENS)
        self.assertEqual(params["output_config"]["effort"], NamePrompt.EFFORT)
        fmt = params["output_config"]["format"]
        self.assertEqual((fmt["type"], fmt["schema"]), ("json_schema", NamePrompt.schema()))
        [turn] = params["messages"]
        [block] = turn["content"]
        self.assertEqual((turn["role"], block["type"]), ("user", "text"))
        for part in (EXCERPT, "Tilda", "Beispielmann", "Ihr Vertrag 4711", "Beispiel Versicherung"):
            self.assertIn(part, block["text"])
        self.assertNotIn(EXCERPT, params["system"][0]["text"], "the static part holds no case")
        self.assertEqual(params["fallbacks"], "default")
        self.assertNotIn("thinking", params)

    def test_verdict_with_usage(self):
        answer = message(json.dumps({"einordnung": "nicht_familie", "vorname": "Tilda"}), input_tokens=900,
                         output_tokens=60)
        verdict = self.transcriber(answer).classify_names(QUESTION)
        self.assertEqual((verdict.verdict, verdict.first_name, verdict.local), ("nicht_familie", "Tilda", False))
        self.assertEqual((verdict.usage.input_tokens, verdict.usage.output_tokens), (900, 60))
        self.assertGreater(verdict.usage.cost(), 0)
        self.assertEqual(len(self.client.calls), 1)

    def test_excerpt_is_not_logged(self):
        answer = message(json.dumps({"einordnung": "familie", "vorname": "Tilda"}))
        with self.assertLogs("finanzanalyse", level="DEBUG") as logs:
            self.transcriber(answer).classify_names(QUESTION)
        self.assertNotIn("0000-111", "\n".join(logs.output))

    def test_refusal_carries_the_usage(self):
        with self.assertRaises(TranscriptionRefusedError) as caught:
            self.transcriber(message("", stop_reason="refusal", category="cyber", input_tokens=700,
                                     output_tokens=5)).classify_names(QUESTION)
        self.assertEqual(caught.exception.usage.input_tokens, 700)

    def test_unusable_answer_carries_the_usage(self):
        with self.assertRaises(InvalidTranscriptionResponseError) as caught:
            self.transcriber(message('{"einordnung": "vielleicht", "vorname": ""}')).classify_names(QUESTION)
        self.assertIsNotNone(caught.exception.usage)

    def test_stack_forwards_and_a_non_api_transcriber_refuses(self):
        fake = FakeTranscriber()
        fake.verdicts["Tilda"] = "familie"
        stack = RangedTranscriber(RetryingTranscriber(fake, sleep=lambda s: None), 64000)
        self.assertEqual(stack.classify_names(QUESTION).verdict, "familie")
        self.assertEqual(fake.questions, [QUESTION])

        class Plain(Transcriber):
            source, model = "lokal", ""

            def transcribe(self, request):
                raise AssertionError

        with self.assertRaises(TranscriptionError):
            Plain().classify_names(QUESTION)
