"""Documents too long for one API answer (review M2): refused locally before any call - preview label
'zu lang für einen Aufruf' - and a paid answer cut off at max_tokens is remembered per sha256 as a paid
failure (preview 'schon bezahlt und gescheitert'), so the next run does not pay again; a higher
[dokumente] max_output_tokens asks for another try. Invented data only."""
import json

from documents.intake.intake_case import IntakeCase
from documents.transcription.fake_sdk_client import message
from documents.transcription.test_claude_transcriber import TranscriberCase
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.errors import DocumentTooLongError, TranscriptionTruncatedError
from finanzanalyse.documents.transcription.output_limit import OutputLimit
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage

LONG_TEXT = "Erfundene Zeile eines sehr langen Vertrags mit vielen Bedingungen.\n" * 3000      # ~200k characters


class TooLongIntakeTest(IntakeCase):
    def test_a_file_too_long_for_one_answer_is_refused_without_a_call(self):
        self.drop("vertrag.txt", LONG_TEXT)
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(data["vorschau"]["zu lang für einen Aufruf"], 1)
        self.assertEqual(data["wuerde_scheitern"], 1)
        self.assertTrue(data["dateien"][0]["zu_lang"])
        out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("vertrag.txt: zu lang für einen Aufruf - geschätzt", out)
        self.assertEqual(self.api_names(), [])
        self.assertTrue((self.zone / "vertrag.txt").is_file())

    def test_a_paid_truncated_answer_is_not_paid_again(self):
        usage = TranscriptionUsage("claude-sonnet-5-5", 30000, 64000)
        self.api.results["lang.txt"] = TranscriptionTruncatedError("lang.txt: Grenze erreicht",
                                                                   max_tokens=64000).with_usage(usage)
        self.drop("lang.txt", "Erfundener Text, dessen Abschrift nicht in eine Antwort passt.\n")
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), ["lang.txt"])
        out, _ = self.run_fails("dokumente", "intake")                   # the second run sends nothing
        self.assertIn("schon einmal an die API geschickt und bezahlt", out)
        self.assertIn("an der Grenze von 64000 Ausgabe-Tokens abgebrochen", out)
        self.assertEqual(self.api_names(), ["lang.txt"])
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        self.assertEqual(json.loads(out)["dateien"][0]["vorschau"], "schon bezahlt und gescheitert")
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b"\n[dokumente]\nmax_output_tokens = 128000\n")
        del self.api.results["lang.txt"]
        self.run_ok("dokumente", "intake")                              # a higher limit: tried again
        self.assertEqual(self.api_names(), ["lang.txt", "lang.txt"])


class OutputLimitTest(TranscriberCase):
    def test_the_estimate(self):
        self.assertEqual(OutputLimit.estimate(10, None), 10 * OutputLimit.TOKENS_PER_PAGE + OutputLimit.RESERVE)
        self.assertEqual(OutputLimit.estimate(None, "x" * 30000), 10000 + OutputLimit.RESERVE)
        OutputLimit.check("a.pdf", 37, None, 64000)
        with self.assertRaisesRegex(DocumentTooLongError, "a.pdf: zu lang für einen Aufruf"):
            OutputLimit.check("a.pdf", 38, None, 64000)

    def test_the_transcriber_refuses_before_the_call_and_names_its_limit_when_cut_off(self):
        transcriber = self.transcriber(message())
        with self.assertRaises(DocumentTooLongError):
            transcriber.transcribe(self.request(pages=80))
        self.assertEqual(self.client.calls, [], "nothing sent")
        truncated = self.transcriber(message(stop_reason="max_tokens"), max_tokens=50000)
        with self.assertRaises(TranscriptionTruncatedError) as caught:
            truncated.transcribe(self.request())
        self.assertEqual(caught.exception.max_tokens, 50000)


if __name__ == "__main__":
    import unittest
    unittest.main()
