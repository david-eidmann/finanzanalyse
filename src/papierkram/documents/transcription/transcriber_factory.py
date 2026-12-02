"""The one place a Transcriber is made - and the one seam tests patch
(mock.patch.object(TranscriberFactory, "create", return_value=FakeTranscriber(...))).

Settings ([dokumente] in settings.toml, all optional, defaults in code; other keys of the table
belong to the rest of the documents module and are left alone):
    modell = "claude-sonnet-5-5"      # or "claude-opus-5-5"
    max_output_tokens = 64000         # 1024 .. 128000
    api_url = "https://api.anthropic.com"   # the endpoint; only this setting changes it
A model given by the caller (--modell) wins over the setting.

Every API transcriber gets the run's Pseudonymiser (settings.toml [pseudonym] and [privat]; a broken table
gives one that refuses every text call - documents/pseudonym).

The client is built with the key and the endpoint given explicitly: ANTHROPIC_BASE_URL and
ANTHROPIC_API_KEY in the environment (papierkram may run as a child of a tool that sets them) never
redirect the documents or the key."""
from __future__ import annotations

import logging

from ...core.data_dir import DataDir
from ..pseudonym.pseudonymiser import Pseudonymiser
from .api_key_source import ApiKeySource
from .claude_transcriber import ClaudeTranscriber
from .errors import TranscriptionSettingsError
from .local_transcriber import LocalTranscriber
from .model_catalog import ModelCatalog
from .secret_scrubber import SecretScrubber
from .transcriber import Transcriber

log = logging.getLogger("papierkram.documents.transcription")


class TranscriberFactory:
    SECTION = "dokumente"
    ENV_FILE = ".env"
    MIN_OUTPUT_TOKENS = 1024
    OFFICIAL_URL = "https://api.anthropic.com"

    @classmethod
    def create(cls, ctx, model: str | None, local: bool) -> Transcriber:
        if local:
            return LocalTranscriber()
        settings = ctx.config.section(cls.SECTION)
        chosen = cls.chosen_model(ctx, model)
        max_tokens = cls._max_tokens(settings)
        source = cls.key_source()
        key = source.read()
        import anthropic  # loaded only for an API transcription

        url = cls._api_url(settings)
        client = anthropic.Anthropic(api_key=key, base_url=url)
        log.debug("Claude transcriber: %s, max_tokens %d, endpoint %s", chosen, max_tokens, url)
        return ClaudeTranscriber(client, chosen, max_tokens=max_tokens, scrubber=SecretScrubber(key),
                                 key_location=source.where(), pseudonymiser=Pseudonymiser.from_config(ctx.config))

    @classmethod
    def chosen_model(cls, ctx, model: str | None) -> str:
        """the model an API transcription of this run uses: the given one, else [dokumente] modell,
        else the default - checked (also for the cost estimate of a dry run, which needs no key)"""
        return ModelCatalog.check_selectable(model or cls._setting_model(ctx.config.section(cls.SECTION)))

    @classmethod
    def max_output_tokens(cls, ctx) -> int:
        """the output limit of one API answer ([dokumente] max_output_tokens, checked) - also for the
        first pass of the intake, which needs no key"""
        return cls._max_tokens(ctx.config.section(cls.SECTION))

    @classmethod
    def key_source(cls) -> ApiKeySource:
        return ApiKeySource(DataDir.repo_root() / cls.ENV_FILE)

    @classmethod
    def _setting_model(cls, settings: dict) -> str:
        value = settings.get("modell", ModelCatalog.DEFAULT)
        if not isinstance(value, str) or not value.strip():
            raise TranscriptionSettingsError(f"[{cls.SECTION}] modell = {value!r}: Modellname erwartet")
        return value.strip()

    @classmethod
    def _api_url(cls, settings: dict) -> str:
        value = settings.get("api_url", cls.OFFICIAL_URL)
        if not isinstance(value, str) or not value.strip().startswith("https://"):
            raise TranscriptionSettingsError(f"[{cls.SECTION}] api_url = {value!r}: https-Adresse erwartet")
        return value.strip()

    @classmethod
    def _max_tokens(cls, settings: dict) -> int:
        value = settings.get("max_output_tokens", ClaudeTranscriber.DEFAULT_MAX_TOKENS)
        if (isinstance(value, bool) or not isinstance(value, int)
                or not cls.MIN_OUTPUT_TOKENS <= value <= ClaudeTranscriber.MAX_TOKENS_LIMIT):
            raise TranscriptionSettingsError(
                f"[{cls.SECTION}] max_output_tokens = {value!r}: ganze Zahl von {cls.MIN_OUTPUT_TOKENS} "
                f"bis {ClaudeTranscriber.MAX_TOKENS_LIMIT} erwartet")
        return value
