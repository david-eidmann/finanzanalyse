"""A ScanModelClient for tests: scripted answers per page, records every request, can raise. No network, no key.

    fake = FakeScanClient({"1.2": FakeScanClient.page(art="leer"),            # by page ref (name 'Seite 1.2')
                           b"<image bytes>": FakeScanClient.check("inhalt"),   # or by the image sent
                           "1.3": InvalidTranscriptionResponseError("kaputt").with_usage(FakeScanClient.USAGE)})
    with mock.patch.object(ScanClientFactory, "create", return_value=fake):  # or ReadingRun(..., client=fake)
        ...
    fake.requests      # dicts: name, ref, model, effort, max_tokens, image, text, system, schema, params

An entry may be a list: one item per call of that page (check first, then reading ...). A page without an
entry gets a default by the schema of the call: the check says 'inhalt', the reader reads 'inhalt'
(lesbarkeit gut, no handwriting - no second reading), the tie-break decides nothing. Every answer carries USAGE priced at the requested
model. params: what ScanModelClient.build_params would send (to test the request shape per model)."""
from __future__ import annotations

import threading

from papierkram.documents.scan.ai.check_prompt import CheckPrompt
from papierkram.documents.scan.ai.scan_answer import ScanAnswer
from papierkram.documents.scan.ai.scan_model_client import ScanModelClient
from papierkram.documents.scan.ai.tie_break_prompt import TieBreakPrompt
from papierkram.documents.scan.ai.verify_prompt import VerifyPrompt
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage


class FakeScanClient:
    USAGE = TranscriptionUsage(model="claude-opus-5-5", input_tokens=10_000, output_tokens=1_000)

    def __init__(self, answers: dict | None = None):
        self.answers = {k: list(v) if isinstance(v, list) else v for k, v in (answers or {}).items()}
        self.requests: list[dict] = []
        self._lock = threading.Lock()

    @staticmethod
    def page(**fields) -> dict:
        answer = {"transkript": "Beispieltext 12,50 EUR", "art": "inhalt", "drehung": 0, "dokumentart": "Rechnung",
                  "absender": "Beispiel GmbH", "empfaenger": "", "datum": "", "zeitraum": "", "titel": "",
                  "formular": "", "bezug": "", "referenzen": [], "seitenangabe": "", "seite": None,
                  "seiten_gesamt": None, "anfang": "ja", "ende": "ja", "anschluss_oben": "", "anschluss_unten": "",
                  "kopie": False, "stuecke": 1, "handschrift": False, "lesbarkeit": "gut", "kuerzel": "",
                  "bereich_text": "", "beschreibung": "Testseite"}
        answer.update(fields)
        return answer

    @staticmethod
    def tie_break(*decisions: tuple) -> dict:
        """the tie-break's answer: (nr, befund, wert) per place"""
        return {"entscheide": [{"nr": nr, "befund": befund, "wert": wert, "begruendung": "Test"}
                               for nr, befund, wert in decisions]}

    @staticmethod
    def check(art: str = "inhalt", grund: str = "Test") -> dict:
        return {"art": art, "grund": grund}

    def call(self, name: str, model: str, system: str, schema: dict, effort: str, max_tokens: int,
             image_jpeg: bytes | None = None, text: str = "", images: tuple = (), slot=None) -> ScanAnswer:
        ref = name.removeprefix("Seite ").strip()
        is_check = system == CheckPrompt.SYSTEM
        is_tie_break = system == TieBreakPrompt.system_text()
        with self._lock:
            self.requests.append({"name": name, "ref": ref, "model": model, "effort": effort,
                                  "max_tokens": max_tokens, "image": image_jpeg, "images": images, "text": text,
                                  "system": system, "schema": schema,
                                  "stage": "pruefen" if is_check else "drittlesen" if is_tie_break else
                                  "klaeren" if system.startswith(VerifyPrompt.PURPOSE) else "lesen",
                                  "params": ScanModelClient.build_params(model, system, schema, effort, max_tokens,
                                                                         image_jpeg, text, images)})
            entry = self.answers.get(image_jpeg, self.answers.get(ref))
            if isinstance(entry, list):
                entry = entry.pop(0) if entry else None
        if entry is None:
            entry = self.check() if is_check else self.tie_break() if is_tie_break else self.page()
        usage = TranscriptionUsage(model=model, input_tokens=self.USAGE.input_tokens,
                                   output_tokens=self.USAGE.output_tokens)
        if isinstance(entry, BaseException):
            if getattr(entry, "usage", None) is not None:
                entry.usage = usage
            raise entry
        return ScanAnswer(dict(entry), model, usage, 0.1)

    def calls_for(self, ref: str) -> list[dict]:
        return [r for r in self.requests if r["ref"] == ref]
