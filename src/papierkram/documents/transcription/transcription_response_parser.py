"""The model's JSON answer (TranscriptionPrompt.schema) -> TranscriptionResult.

Structured output guarantees the shape; this re-checks it anyway (the error names the file and
the field) and normalises: texts stripped, null texts -> "", tags without blanks and duplicates,
dates parsed. An empty transcript is an error - a stored empty transcript would look complete.
parse_header: the answer of a header-only call (HeaderPrompt) - the same fields, the transcript given.
With classification rules (the request classified): wichtigkeit and kategorie are read too (ClassificationPrompt)."""
from __future__ import annotations

import json
from datetime import date

from ..classification.classification_prompt import ClassificationPrompt
from .errors import InvalidTranscriptionResponseError
from .transcription_result import TranscriptionResult


class TranscriptionResponseParser:
    def __init__(self, file_name: str, classification=None):
        self.file_name = file_name
        self.classification = classification      # ClassificationRules: the answer carries wichtigkeit/kategorie

    def parse(self, raw: str, *, seiten: int | None, quelle: str, modell: str, prompt_version: int,
              input_tokens: int, output_tokens: int) -> TranscriptionResult:
        data = self._data(raw)
        text = self._text(data, "transkript", nullable=False)
        if not text:
            raise self._error("die Abschrift ist leer")
        return self._result(data, text + "\n", seiten=seiten, quelle=quelle, modell=modell,
                            prompt_version=prompt_version, input_tokens=input_tokens, output_tokens=output_tokens)

    def parse_header(self, raw: str, *, text: str, seiten: int | None, quelle: str, modell: str,
                     prompt_version: int, input_tokens: int, output_tokens: int) -> TranscriptionResult:
        """the answer of a header-only call (HeaderPrompt.schema, no `transkript`): the transcript is
        `text`, given by the caller (the locally extracted text with its notes)"""
        if not text.strip():
            raise self._error("kein Text für die Abschrift")
        return self._result(self._data(raw), text, seiten=seiten, quelle=quelle, modell=modell,
                            prompt_version=prompt_version, input_tokens=input_tokens, output_tokens=output_tokens)

    def _data(self, raw: str) -> dict:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise self._error(f"kein gültiges JSON (Zeichen {e.pos})") from None
        if not isinstance(data, dict):
            raise self._error("kein JSON-Objekt")
        return data

    def _result(self, data: dict, text: str, *, seiten: int | None, quelle: str, modell: str,
                prompt_version: int, input_tokens: int, output_tokens: int) -> TranscriptionResult:
        amount = data.get("betrag_cent")
        if amount is not None and (isinstance(amount, bool) or not isinstance(amount, int)):
            raise self._error(f"betrag_cent = {amount!r}: ganze Zahl erwartet")
        return TranscriptionResult(
            text=text,
            datum=self._date(data, "datum"),
            absender=self._text(data, "absender"),
            titel=self._text(data, "titel"),
            kurzname=self._text(data, "kurzname"),
            zusammenfassung=self._text(data, "zusammenfassung"),
            tags=self._tags(data.get("tags")),
            betrag_cent=None if amount is None else abs(amount),
            faellig=self._date(data, "faellig"),
            frist=self._date(data, "frist"),
            frist_text=self._text(data, "frist_text"),
            handlungsbedarf=self._text(data, "handlungsbedarf"),
            referenzen=self._references(data.get("referenzen")),
            seiten=seiten, quelle=quelle, modell=modell, prompt_version=prompt_version,
            input_tokens=input_tokens, output_tokens=output_tokens,
            classification=self._classification(data))

    def _classification(self, data: dict):
        """wichtigkeit/kategorie when the request classified; an answer without both keys leaves them open (the
        document is still stored, 'dokumente einstufen' fills them later) - a wrong value is an error"""
        if self.classification is None or ("wichtigkeit" not in data and "kategorie" not in data):
            return None
        return ClassificationPrompt.parse(data, self.classification, self.file_name)

    def _text(self, data: dict, key: str, nullable: bool = True) -> str:
        value = data.get(key)
        if value is None and nullable:
            return ""
        if not isinstance(value, str):
            raise self._error(f"{key}: Text erwartet, bekommen {type(value).__name__}")
        return value.strip()

    def _date(self, data: dict, key: str) -> date | None:
        value = data.get(key)
        if value is None or value == "":
            return None
        if not isinstance(value, str):
            raise self._error(f"{key}: Datum erwartet, bekommen {type(value).__name__}")
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            raise self._error(f"{key} = {value!r}: kein Datum JJJJ-MM-TT") from None

    def _tags(self, value) -> tuple[str, ...]:
        if value is None:
            return ()
        if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
            raise self._error("tags: Liste von Texten erwartet")
        seen, tags = set(), []
        for tag in (t.strip() for t in value):
            if tag and tag.casefold() not in seen:
                seen.add(tag.casefold())
                tags.append(tag)
        return tuple(tags)

    def _references(self, value) -> tuple[tuple[str, str], ...]:
        if value is None:
            return ()
        if not isinstance(value, list):
            raise self._error("referenzen: Liste erwartet")
        refs = []
        for item in value:
            if not (isinstance(item, dict) and isinstance(item.get("art"), str)
                    and isinstance(item.get("wert"), str)):
                raise self._error("referenzen: Einträge mit 'art' und 'wert' (Text) erwartet")
            kind, val = item["art"].strip(), item["wert"].strip()
            if val and (kind, val) not in refs:
                refs.append((kind, val))
        return tuple(refs)

    def _error(self, detail: str) -> InvalidTranscriptionResponseError:
        return InvalidTranscriptionResponseError(f"{self.file_name}: Antwort der API unbrauchbar - {detail}")
