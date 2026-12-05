"""The one place the scan model client is made - and the one seam tests patch
(mock.patch.object(ScanClientFactory, "create", return_value=FakeScanClient(...))).

Same key source and endpoint as every API call of the program (TranscriberFactory: <repo>/.env or
CLAUDE_API_KEY, [dokumente] api_url; never ANTHROPIC_* from the environment). gate: the run's BatchGate of the
stage (ScanBatch.gate), put in front of the transcriber (defer_to) - None: every call direct as before."""
from __future__ import annotations

from ...transcription.claude_transcriber import ClaudeTranscriber
from ...transcription.transcriber_factory import TranscriberFactory
from .scan_model_client import ScanModelClient


class ScanClientFactory:
    @classmethod
    def create(cls, ctx, gate=None) -> ScanModelClient:
        transcriber = TranscriberFactory.create(ctx, None, local=False)
        if not isinstance(transcriber, ClaudeTranscriber):      # create(local=False) always builds one
            raise TypeError(f"ScanClientFactory: {transcriber!r} ist kein API-Transkribierer")
        if gate is not None:
            transcriber.defer_to(gate)
        return ScanModelClient(transcriber)
