"""TranscriberFactory (settings, model choice, key), ModelCatalog prices, TranscriptionPrompt, and the
FakeTranscriber other packages use. No network: the SDK client is constructed but never called."""
import logging
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from finanzanalyse.core.config import Config
from finanzanalyse.documents.transcription.api_key_source import ApiKeySource
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.errors import (ApiKeyMissingError, TranscriptionRefusedError,
                                                          TranscriptionSettingsError)
from finanzanalyse.documents.transcription.local_transcriber import LocalTranscriber
from finanzanalyse.documents.transcription.model_catalog import ModelCatalog
from finanzanalyse.documents.transcription.transcriber_factory import TranscriberFactory
from finanzanalyse.documents.transcription.transcription_hints import TranscriptionHints
from finanzanalyse.documents.transcription.transcription_prompt import TranscriptionPrompt
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from support.fake_transcriber import FakeTranscriber
from support.scratch_dirs import TempDirTestCase

INVENTED_KEY = "sk-ant-api03-ERFUNDEN2222fabriktest2222def"


class FactoryTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.env_file = self.tmp / ".env"
        self.env_file.write_text(f"CLAUDE_API_KEY={INVENTED_KEY}\n", encoding="utf-8")
        source = ApiKeySource(self.env_file, environ={})
        patcher = mock.patch.object(TranscriberFactory, "key_source", return_value=source)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def ctx(**dokumente):
        return SimpleNamespace(config=Config.from_dict({"dokumente": dokumente} if dokumente else {}))

    def test_local_needs_no_key(self):
        self.env_file.unlink()
        self.assertIsInstance(TranscriberFactory.create(self.ctx(), None, local=True), LocalTranscriber)

    def test_defaults(self):
        with self.assertLogs("finanzanalyse", level=logging.DEBUG) as logs:
            t = TranscriberFactory.create(self.ctx(), None, local=False)
        self.assertIsInstance(t, ClaudeTranscriber)
        self.assertEqual((t.model, t.max_tokens, t.source), ("claude-sonnet-5-5", 64000, "api"))
        self.assertNotIn(INVENTED_KEY, "\n".join(logs.output) + repr(t))

    def test_settings_and_argument(self):
        t = TranscriberFactory.create(self.ctx(modell="claude-opus-5-5", max_output_tokens=90000,
                                               regeln_verzeichnis="x"), None, local=False)
        self.assertEqual((t.model, t.max_tokens), ("claude-opus-5-5", 90000))
        t = TranscriberFactory.create(self.ctx(modell="claude-opus-5-5"), "claude-sonnet-5-5", local=False)
        self.assertEqual(t.model, "claude-sonnet-5-5")

    def test_invalid_settings(self):
        for kw in ({"modell": "gpt-irgendwas"}, {"modell": 5}, {"max_output_tokens": 500},
                   {"max_output_tokens": 200000}, {"max_output_tokens": True}):
            with self.subTest(kw=kw), self.assertRaises(TranscriptionSettingsError):
                TranscriberFactory.create(self.ctx(**kw), None, local=False)

    def test_missing_key(self):
        self.env_file.unlink()
        with self.assertRaises(ApiKeyMissingError):
            TranscriberFactory.create(self.ctx(), None, local=False)



class KeySourceLocationTest(TempDirTestCase):
    def test_points_at_repo_env_without_reading_it(self):
        source = TranscriberFactory.key_source()
        self.assertEqual(source.env_file.name, ".env")
        self.assertTrue((source.env_file.parent / "pyproject.toml").is_file())


class CatalogTest(TempDirTestCase):
    def test_prices(self):
        self.assertEqual(ModelCatalog.cost("claude-sonnet-5-5", 1_000_000, 100_000), Decimal("3"))
        self.assertEqual(ModelCatalog.cost("claude-opus-5-5", 500_000, 50_000), Decimal("3"))
        self.assertIsNone(ModelCatalog.cost("claude-unbekannt", 1, 1))
        self.assertIn(ModelCatalog.DEFAULT, ModelCatalog.SELECTABLE)


class PromptTest(TempDirTestCase):
    def test_schema_and_texts(self):
        schema = TranscriptionPrompt.schema()
        self.assertEqual(list(schema["properties"])[0], "transkript")
        self.assertEqual(schema["required"], list(schema["properties"]))
        self.assertFalse(schema["additionalProperties"])
        prompt = TranscriptionPrompt((("kfw", "KfW-Kredite"), ("neu", "")))
        system = prompt.system_text()
        for phrase in ("[unleserlich]", "<!-- Seite N -->", "`kfw`: KfW-Kredite", "- `neu`"):
            self.assertIn(phrase, system)
        self.assertIn("noch keine Tagliste", TranscriptionPrompt().system_text())
        request = TranscriptionRequest(self.tmp / "a.png", "image/png", date(2026, 11, 29),
                                       hints=TranscriptionHints(note="vom Verein", tags=("verein",)))
        user = prompt.user_text(request, 1)
        self.assertIn("a.png (Bild (PNG), 1 Seite)", user)
        self.assertIn("Notiz von Gunnar: vom Verein", user)
        self.assertIsInstance(TranscriptionPrompt.VERSION, int)


class FakeTranscriberTest(TempDirTestCase):
    def test_canned_default_raise_record(self):
        refused = TranscriptionRefusedError("b.pdf: abgelehnt")
        fake = FakeTranscriber({"a.pdf": FakeTranscriber.result(titel="A"), "b.pdf": refused})
        req = lambda name: TranscriptionRequest(self.tmp / name, "application/pdf", date(2026, 11, 29))
        with mock.patch.object(TranscriberFactory, "create", return_value=fake):
            t = TranscriberFactory.create(None, None, False)
            self.assertEqual(t.transcribe(req("a.pdf")).titel, "A")
            self.assertEqual(t.transcribe(req("c.pdf")).titel, "c")
            with self.assertRaises(TranscriptionRefusedError):
                t.transcribe(req("b.pdf"))
        self.assertEqual([r.file_name for r in fake.requests], ["a.pdf", "c.pdf", "b.pdf"])
        with self.assertRaises(KeyError):
            FakeTranscriber(default=None).transcribe(req("x.pdf"))
