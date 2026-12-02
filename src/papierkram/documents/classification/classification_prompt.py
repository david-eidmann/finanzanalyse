"""The classification part of every header-producing prompt, and the small call of 'dokumente einstufen'.

Shared (the one place): properties() - the two answer fields `wichtigkeit` (integer 1..10) and `kategorie`
(one 'haupt/unter' of the catalogue as enum, so the answer cannot leave it) that TranscriptionPrompt and
HeaderPrompt add to their schema when the request carries the rules; ClassificationRules.guide() is the text
they add to their system text; parse() reads the two fields back (a value outside 1..10 or outside the
catalogue is an InvalidTranscriptionResponseError - nothing stored, the call is paid).

Own: the backfill call (system_text, user_text, schema): ONE text request per archived document with what
the archive already knows - title, sender, date, tags, summary and the first EXCERPT_CHARS characters of the
transcript (cut at a line end). EXCERPT_CHARS: a first page of a letter is 1.5-3k characters; 3,000 shows the
letterhead, subject and the opening, which decide importance and life area, and keeps a call near 2.5k input
tokens (system text with catalogue ~1.6k, cached). VERSION: wording of this call (raise on change).
INPUT_OVERHEAD_TOKENS / OUTPUT_TOKENS / CHARS_PER_TOKEN: the estimate of a preview (measured on invented
documents, see docs/archiv.md "Einstufung"). EFFORT 'low': a classification (claude-api skill)."""
from __future__ import annotations

import json
import math
from decimal import Decimal

from ..transcription.errors import InvalidTranscriptionResponseError
from .classification import Classification
from .classification_rules import ClassificationRules

PURPOSE = """\
Du stufst Dokumente aus dem privaten Papierarchiv von Gunnar ein. Gunnar führt keine Ablage: das Archiv ist \
die einzige Fassung seiner Unterlagen. Du bekommst nicht das Dokument, sondern was das Archiv darüber weiß: \
Titel, Absender, Datum, Schlagwörter, eine Zusammenfassung und den Anfang der Abschrift. Daraus bestimmst du \
zwei Angaben – wie wichtig das Papier ist und in welchen Lebensbereich es gehört. Antworte nur mit dem JSON \
nach dem Schema."""


class ClassificationPrompt:
    VERSION = 1
    EXCERPT_CHARS = 3_000
    MAX_TOKENS = 2_000
    EFFORT = "low"
    INPUT_OVERHEAD_TOKENS = 2_200
    CHARS_PER_TOKEN = Decimal("3")
    OUTPUT_TOKENS = 150

    def __init__(self, rules: ClassificationRules):
        self.rules = rules

    # --- shared with the transcription and header prompts ---------------------------------------------
    @staticmethod
    def properties(rules: ClassificationRules) -> dict:
        low, high = ClassificationRules.IMPORTANCE
        return {"wichtigkeit": {"type": "integer", "description": f"{low} bis {high} nach der Regel"},   # the schema is not masked: no name
                "kategorie": {"type": "string", "enum": list(rules.pairs()),
                              "description": "haupt/unter aus der Liste"}}

    @staticmethod
    def parse(data: dict, rules: ClassificationRules, name: str) -> Classification:
        """the two fields of an answer -> Classification; anything outside the scale or catalogue is an error"""
        importance, pair = data.get("wichtigkeit"), data.get("kategorie")
        low, high = ClassificationRules.IMPORTANCE
        if type(importance) is not int or not low <= importance <= high:
            raise InvalidTranscriptionResponseError(
                f"{name}: Antwort der API unbrauchbar - wichtigkeit = {importance!r}: {low} bis {high} erwartet")
        main, _, sub = pair.partition("/") if isinstance(pair, str) else ("", "", "")
        if not sub or not rules.known(main, sub):
            raise InvalidTranscriptionResponseError(
                f"{name}: Antwort der API unbrauchbar - kategorie = {pair!r} steht nicht in {rules.FILE_NAME}")
        return Classification(importance, main, sub)

    # --- the backfill call ----------------------------------------------------------------------------
    def system_text(self) -> str:
        return f"{PURPOSE}\n\n{self.rules.guide()}"

    def schema(self) -> dict:
        properties = self.properties(self.rules)
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}

    @classmethod
    def excerpt(cls, text: str) -> str:
        """the first EXCERPT_CHARS characters of the transcript, cut at the last line end inside them"""
        text = (text or "").strip()
        if len(text) <= cls.EXCERPT_CHARS:
            return text
        cut = text.rfind("\n", 0, cls.EXCERPT_CHARS)
        return text[:cut if cut > 0 else cls.EXCERPT_CHARS] + "\n[… gekürzt]"

    def user_text(self, *, title: str, sender: str, date: str, tags, summary: str, text: str,
                  file_name: str) -> str:
        lines = [f"Datei: {file_name}", f"Titel: {title or '(ohne)'}", f"Absender: {sender or '(unbekannt)'}",
                 f"Datum: {date or '(unbekannt)'}", f"Schlagwörter: {', '.join(tags) or '(keine)'}",
                 f"Zusammenfassung: {summary or '(keine)'}", "", "Anfang der Abschrift:", "",
                 self.excerpt(text) or "(keine Abschrift - ein Scan ohne Text)"]
        return "\n".join(lines)

    def build_params(self, model: str, user_text: str, refusal_fallback_beta: str | None) -> dict:
        """the keyword arguments of the call (client.beta.messages.stream; public for tests)"""
        params = {
            "model": model,
            "max_tokens": self.MAX_TOKENS,
            "system": [{"type": "text", "text": self.system_text(), "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": user_text}]}],
            "output_config": {"effort": self.EFFORT, "format": {"type": "json_schema", "schema": self.schema()}},
        }
        if refusal_fallback_beta:
            params["betas"] = [refusal_fallback_beta]
            params["fallbacks"] = "default"
        return params

    def answer(self, raw: str, name: str) -> Classification:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise InvalidTranscriptionResponseError(f"{name}: Antwort der API unbrauchbar - kein JSON ({e.pos})") from None
        if not isinstance(data, dict):
            raise InvalidTranscriptionResponseError(f"{name}: Antwort der API unbrauchbar - kein JSON-Objekt")
        return self.parse(data, self.rules, name)

    @classmethod
    def input_tokens(cls, chars: int) -> int:
        """estimated input tokens of one call whose header and excerpt have `chars` characters"""
        return cls.INPUT_OVERHEAD_TOKENS + math.ceil(Decimal(max(0, chars)) / cls.CHARS_PER_TOKEN)
