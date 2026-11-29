"""ApiKeySource: environment first, then <repo>/.env (here a temp file with an invented key); the key
never appears in a message, a log line or a repr."""
import logging

from finanzanalyse.documents.transcription.api_key_source import ApiKeySource
from finanzanalyse.documents.transcription.errors import ApiKeyMissingError
from finanzanalyse.documents.transcription.secret_scrubber import SecretScrubber
from support.scratch_dirs import TempDirTestCase

INVENTED_KEY = "sk-ant-api03-ERFUNDEN1111nurfuertests1111abc"


class ApiKeySourceTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.env_file = self.tmp / ".env"

    def source(self, environ=None):
        return ApiKeySource(self.env_file, environ={} if environ is None else environ)

    def test_environment_wins(self):
        self.env_file.write_text("CLAUDE_API_KEY=aus-der-datei-0000\n", encoding="utf-8")
        self.assertEqual(self.source({"CLAUDE_API_KEY": f"  {INVENTED_KEY} "}).read(), INVENTED_KEY)

    def test_env_file_forms(self):
        for line in (f"CLAUDE_API_KEY={INVENTED_KEY}", f'CLAUDE_API_KEY="{INVENTED_KEY}"',
                     f"export CLAUDE_API_KEY='{INVENTED_KEY}'", f"CLAUDE_API_KEY = {INVENTED_KEY}  # Kommentar"):
            with self.subTest(line=line[:20]):
                self.env_file.write_text(f"# Kommentar\n\nANDERES=1\n{line}\n", encoding="utf-8")
                self.assertEqual(self.source().read(), INVENTED_KEY)

    def test_empty_environment_value_falls_back_to_file(self):
        self.env_file.write_text(f"CLAUDE_API_KEY={INVENTED_KEY}\n", encoding="utf-8")
        self.assertEqual(self.source({"CLAUDE_API_KEY": ""}).read(), INVENTED_KEY)

    def test_missing_says_where_to_put_it(self):
        for content in (None, "ANDERES=1\n", "CLAUDE_API_KEY=\n"):
            with self.subTest(content=content):
                if content is None:
                    self.env_file.unlink(missing_ok=True)
                else:
                    self.env_file.write_text(content, encoding="utf-8")
                with self.assertRaises(ApiKeyMissingError) as cm:
                    self.source().read()
                self.assertIn("CLAUDE_API_KEY", str(cm.exception))
                self.assertIn(str(self.env_file), str(cm.exception))

    def test_key_never_in_logs_messages_repr(self):
        self.env_file.write_text(f"kaputte zeile {INVENTED_KEY}\nCLAUDE_API_KEY={INVENTED_KEY}\n", encoding="utf-8")
        source = self.source()
        with self.assertLogs("finanzanalyse", level=logging.DEBUG) as logs:
            self.assertEqual(source.read(), INVENTED_KEY)
        self.assertNotIn(INVENTED_KEY, "\n".join(logs.output))
        self.assertIn("line 1", "\n".join(logs.output))
        self.assertNotIn(INVENTED_KEY, repr(source))
        scrubber = SecretScrubber(INVENTED_KEY)
        self.assertNotIn(INVENTED_KEY, repr(scrubber))
        self.assertEqual(scrubber.scrub(f"x {INVENTED_KEY} y"), f"x {SecretScrubber.MASK} y")
        self.assertEqual(SecretScrubber().scrub("key sk-ant-abcdefgh12345 end"), f"key {SecretScrubber.MASK} end")
