"""GroupingModel over the program's API seam: the request is built like every scan call
(ScanModelClient.build_params: cached system text, output_config with effort and json_schema, refusal
fallback where the model has one), only the user content is the grouping's own list of blocks (window text,
and for a clarification several labelled page images). The call itself is ClaudeTranscriber.structured_call
(streaming, stop_reason, error translation, usage) with the scan retry policy; the answer is checked against
the schema (AnswerSchemaCheck). Construct with ScanClientFactory's transcriber, or in tests with a fake.
It masks nothing itself: a text-only grouping call arrives here already pseudonymised (GroupingCall), its
answer goes back masked and GroupingCall maps it back."""
from __future__ import annotations

import json

from ...transcription.errors import InvalidTranscriptionResponseError
from ..ai.answer_schema_check import AnswerSchemaCheck
from ..ai.scan_call_retry import ScanCallRetry
from ..ai.scan_model_client import ScanModelClient


class ScanModelAdapter:
    TRUNCATED_ADVICE = "die Ordnung dieses Ausschnitts bleibt offen; ein späterer Lauf versucht es erneut"

    def __init__(self, transcriber, retry: ScanCallRetry | None = None):
        self._transcriber = transcriber
        self._retry = retry if retry is not None else ScanCallRetry(transcriber)

    def ask(self, *, model: str, system: str, content: list[dict], schema: dict, effort: str,
            max_tokens: int) -> tuple[dict, object]:
        params = ScanModelClient.build_params(model, system, schema, effort, max_tokens, None, "-")
        params["messages"] = [{"role": "user", "content": list(content)}]
        name = "Ordnung"

        def parse(answer: str, answered_by: str, usage):
            try:
                data = json.loads(answer)
            except ValueError as e:
                raise InvalidTranscriptionResponseError(f"{name}: Antwort ist kein JSON ({e})") from None
            problems = AnswerSchemaCheck.problems(data, schema)
            if problems:
                raise InvalidTranscriptionResponseError(f"{name}: Antwort passt nicht zum Schema: "
                                                        + "; ".join(problems[:5]))
            return data

        data, _answered_by, usage = self._retry.call(
            name, lambda: self._transcriber.structured_call(name, params, max_tokens, self.TRUNCATED_ADVICE, parse))
        return data, usage
