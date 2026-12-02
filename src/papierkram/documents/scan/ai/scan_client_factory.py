"""The one place the scan model client is made - and the one seam tests patch
(mock.patch.object(ScanClientFactory, "create", return_value=FakeScanClient(...))).

Same key source and endpoint as every API call of the program (TranscriberFactory: <repo>/.env or
CLAUDE_API_KEY, [dokumente] api_url; never ANTHROPIC_* from the environment)."""
from __future__ import annotations

from ...transcription.claude_transcriber import ClaudeTranscriber
from ...transcription.transcriber_factory import TranscriberFactory
from .scan_model_client import ScanModelClient


class ScanClientFactory:
    @classmethod
    def create(cls, ctx) -> ScanModelClient:
        transcriber = TranscriberFactory.create(ctx, None, local=False)
        if not isinstance(transcriber, ClaudeTranscriber):      # create(local=False) always builds one
            raise TypeError(f"ScanClientFactory: {transcriber!r} ist kein API-Transkribierer")
        return ScanModelClient(transcriber)
