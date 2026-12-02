"""The mapping of ONE API call (per call, never stored or shared - a persistent table would link the calls
of two documents through the same placeholder, which is exactly what an attacker at the provider should not
get):

- mask(text): every listed term (PseudonymTerms) and every pattern find (SensitivePatterns) becomes a
  placeholder; overlapping finds: the longer one wins, then the lower rank (a listed term before a pattern).
  The same original string gets the same placeholder in every text of the call (system text excepted: it is
  never masked). replacements counts the occurrences replaced, by_kind per kind.
- reveal(text): every placeholder of the call back to its original; a placeholder the call never sent is a
  PseudonymAnswerError (the answer is not stored).
- reveal_json(raw): the model's JSON answer with every string value revealed (keys untouched), as JSON
  again for the ordinary parser; before that, a protected TERM in the raw answer that the outgoing text did
  not contain - and that the unmasked part of the request (the system text: tag catalogue) does not explain
  - is a PseudonymAnswerError: the model guessed or knew it. Not parseable as JSON: returned unchanged (the
  parser reports it).
Errors never name a term or a value - only the kind."""
from __future__ import annotations

import json

from .placeholder import Placeholder
from .pseudonym_answer_error import PseudonymAnswerError
from .pseudonym_term import PseudonymTerm
from .sensitive_patterns import SensitivePatterns
from .sensitive_span import SensitiveSpan


class PseudonymSession:
    def __init__(self, terms: tuple[PseudonymTerm, ...], patterns: SensitivePatterns, label: str = "",
                 unmasked: str = ""):
        self._terms = terms
        self._patterns = patterns
        self.label = label                       # the case in error messages (file name, 'Einordnung 3')
        self._unmasked = unmasked                # what goes out unmasked (system text): terms there are no guess
        self._by_original: dict[tuple[str, str], str] = {}
        self._by_placeholder: dict[tuple[str, int], str] = {}
        self._counters: dict[str, int] = {}
        self.replacements = 0
        self.by_kind: dict[str, int] = {}

    # --- outgoing ----------------------------------------------------------------------------------
    def mask(self, text: str, patterns: bool = True) -> str:
        """patterns False: only the listed terms (the program's own system text: its example numbers stay)"""
        spans = self._chosen(self._finds(text, patterns))
        out, at = [], 0
        for span in spans:
            out += [text[at:span.start], self._placeholder(span.kind, text[span.start:span.end])]
            at = span.end
            self.replacements += 1
            self.by_kind[span.kind] = self.by_kind.get(span.kind, 0) + 1
        out.append(text[at:])
        return "".join(out)

    def _finds(self, text: str, patterns: bool = True) -> list[SensitiveSpan]:
        spans = [SensitiveSpan(m.start(), m.end(), t.kind, t.rank) for t in self._terms for m in t.regex.finditer(text)
                 if m.end() > m.start()]
        return spans + self._patterns.find(text) if patterns else spans

    @staticmethod
    def _chosen(spans: list[SensitiveSpan]) -> list[SensitiveSpan]:
        """non-overlapping, longest first, then rank, then position"""
        taken: list[SensitiveSpan] = []
        for span in sorted(spans, key=lambda s: (-s.length, s.rank, s.start)):
            if all(span.end <= t.start or span.start >= t.end for t in taken):
                taken.append(span)
        return sorted(taken, key=lambda s: s.start)

    def _placeholder(self, kind: str, original: str) -> str:
        key = (kind, original)
        if key not in self._by_original:
            number = self._counters.get(kind, 0) + 1
            self._counters[kind] = number
            self._by_original[key] = Placeholder.text(kind, number)
            self._by_placeholder[(kind, number)] = original
        return self._by_original[key]

    @property
    def placeholders(self) -> int:
        """the distinct placeholders of the call"""
        return len(self._by_placeholder)

    # --- answer -------------------------------------------------------------------------------------
    def reveal(self, text: str) -> str:
        def back(m) -> str:
            key = (m.group(1), int(m.group(2)))
            if key not in self._by_placeholder:
                raise PseudonymAnswerError(f"{self.label}: Antwort der API enthält den Platzhalter {m.group(1)}-"
                                           f"{m.group(2)}, den der Aufruf nicht gesendet hat - nichts gespeichert")
            return self._by_placeholder[key]
        return Placeholder.FOUND.sub(back, text)

    def reveal_json(self, raw: str) -> str:
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw
        self._check_guess(data)
        return json.dumps(self._walk(data), ensure_ascii=False)

    def _walk(self, value):
        if isinstance(value, str):
            return self.reveal(value)
        if isinstance(value, list):
            return [self._walk(v) for v in value]
        if isinstance(value, dict):
            return {k: self._walk(v) for k, v in value.items()}
        return value

    def _check_guess(self, data) -> None:
        texts = list(self._strings(data))
        for term in self._terms:
            if any(term.regex.search(Placeholder.FOUND.sub(" ", t)) for t in texts) \
                    and not term.regex.search(self._unmasked):
                raise PseudonymAnswerError(f"{self.label}: Antwort der API enthält einen geschützten Begriff (Art "
                                           f"{term.kind}), den der Aufruf nicht gesendet hat - nichts gespeichert")

    @classmethod
    def _strings(cls, value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            for v in value:
                yield from cls._strings(v)
        elif isinstance(value, dict):
            for v in value.values():
                yield from cls._strings(v)
