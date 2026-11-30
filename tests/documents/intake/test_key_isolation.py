"""The suite never depends on Gunnar's real API key: a preview of a new API file works with no
CLAUDE_API_KEY in the environment and no <repo>/.env, and reaching the real .env fails the test."""
import json
import os
from unittest import mock

from finanzanalyse.documents.transcription.api_key_source import ApiKeySource
from documents.intake.intake_case import IntakeCase
from support.key_isolation import KeyAccessError


class KeyIsolationTest(IntakeCase):
    def test_preview_needs_no_real_key_and_real_env_file_is_guarded(self):
        self.drop("brief.txt", "Erfundener Brief.\n")
        with mock.patch.dict(os.environ):
            os.environ.pop(ApiKeySource.VARIABLE, None)
            code, out, err = self.finanz("dokumente", "intake", "--dry-run", "--json")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(json.loads(out)["dateien"][0]["grund"])
        self.assertEqual(self.create_calls, [], "preview: no transcriber")
        self.assertEqual(self.key_isolation.files_read, [], "the key came from the invented dict, no file")

        with self.assertRaises(KeyAccessError):      # the real file is never opened, loudly
            ApiKeySource(self.key_isolation.real_env_file, environ={}).read()
        with self.assertRaises(KeyAccessError):      # nor the process environment
            ApiKeySource(self.tmp / "keine.env").read()
        self.key_isolation.violations.clear()        # provoked on purpose: not a failure of this test
