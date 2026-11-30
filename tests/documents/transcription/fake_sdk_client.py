"""A stand-in for anthropic.Anthropic: client.beta.messages.stream(**params) records the params and
returns a context manager whose get_final_message() gives a canned message or raises a canned
SDK exception - the same outcome for every call, or (a list) one outcome per call in order. No network. Plus builders for messages and SDK exceptions."""
from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx2

URL = "https://api.invalid/v1/messages"


class FakeStream:
    def __init__(self, outcome):
        self.outcome = outcome

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


class FakeMessages:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls: list[dict] = []

    def stream(self, **params):
        self.calls.append(params)
        if isinstance(self.outcome, list):
            if len(self.calls) > len(self.outcome):
                raise AssertionError(f"call {len(self.calls)} was not expected")
            return FakeStream(self.outcome[len(self.calls) - 1])
        return FakeStream(self.outcome)


class FakeSdkClient:
    def __init__(self, outcome):
        self.messages = FakeMessages(outcome)
        self.beta = SimpleNamespace(messages=self.messages)

    @property
    def calls(self) -> list[dict]:
        return self.messages.calls


def answer(**fields) -> dict:
    data = {"transkript": "<!-- Seite 1 -->\n\nBeispielwerke GmbH\n\n<!-- Seite 2 -->\n\n| Posten | Betrag |\n|---|---|\n| Strom | 12,34 € |",
            "datum": "2026-11-14", "absender": "Beispielwerke GmbH", "titel": "Jahresabrechnung Strom 2026",
            "kurzname": "Beispielwerke Jahresabrechnung Strom", "zusammenfassung": "Eine erfundene Abrechnung.",
            "tags": ["rechnung", "haus"], "betrag_cent": 1234, "faellig": "2026-12-01", "frist": None,
            "frist_text": "", "handlungsbedarf": "Nachzahlung überweisen",
            "referenzen": [{"art": "Kundennummer", "wert": "K-000123"}]}
    data.update(fields)
    return data


def message(data: dict | str | None = None, stop_reason: str = "end_turn", model: str = "claude-sonnet-5-5",
            input_tokens: int = 3000, output_tokens: int = 800, cache_read: int = 0, cache_write: int = 0,
            blocks: list | None = None, category: str | None = None, cache_write_1h: int = 0,
            iterations: list | None = None):
    text = data if isinstance(data, str) else json.dumps(answer() if data is None else data, ensure_ascii=False)
    content = blocks if blocks is not None else [SimpleNamespace(type="thinking", thinking=""),
                                                SimpleNamespace(type="text", text=text)]
    details = SimpleNamespace(type="refusal", category=category, explanation=None) if stop_reason == "refusal" else None
    usage = SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                            cache_creation_input_tokens=cache_write, cache_read_input_tokens=cache_read,
                            cache_creation=SimpleNamespace(ephemeral_1h_input_tokens=cache_write_1h,
                                                           ephemeral_5m_input_tokens=cache_write - cache_write_1h),
                            iterations=iterations)
    return SimpleNamespace(stop_reason=stop_reason, stop_details=details, content=content, usage=usage, model=model)


def status_error(cls, status: int, text: str):
    response = httpx2.Response(status, request=httpx2.Request("POST", URL))
    return cls(text, response=response, body=None)


def connection_error(text: str = "Connection error."):
    return anthropic.APIConnectionError(message=text, request=httpx2.Request("POST", URL))
