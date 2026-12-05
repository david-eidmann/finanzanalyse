"""The mapping of ONE API call (per call, never stored or shared - a persistent table would link the calls
of two documents through the same placeholder, which is exactly what an attacker at the provider should not
get):

- mask(text): every listed term (PseudonymTerms) and every pattern find (SensitivePatterns) becomes a
  placeholder; overlapping finds: the longer one wins, then the lower rank (a listed term before a pattern).
  The same original string gets the same placeholder in every text of the call (the system text included,
  which is masked with the listed terms only, never with the patterns - Pseudonymiser.mask_all); so does
  every spelling of one listed term without wildcard ('Beispielmann', 'BEISPIELMANN', 'Beispielmanns'):
  the model must see that it is the same name (the grouping links pages by it, Gunnar 2026-12-02). Such a
  placeholder maps back to the spelling seen first. replacements counts the occurrences replaced, by_kind per kind.
- reveal(text): every placeholder of the call back to its original; a placeholder the call never sent is a
  PseudonymAnswerError (the answer is not stored). strict=False (the grouping of 'scan lauf', whose paid
  answers are cached even when unusable): such a placeholder stays as it is and is listed in `unknown` - the
  caller treats the answer as unusable.
- reveal_data(data): the same for an already parsed JSON answer (reveal_json is built on it).
- reveal_json(raw): the model's JSON answer with every string value revealed (keys untouched), as JSON
  again for the ordinary parser; before that, a protected TERM in the raw answer that the outgoing text did
  not contain - and that the unmasked part of the request (the system text: tag catalogue) does not explain
  - is a NOTICE, not a failure (Gunnar 2026-12-02): nothing of it was sent, so nothing leaked; the model
  inferred it from context, or a variant slipped through the masking. Its kind goes into unsent (once per
  kind and call), the answer is stored and the run reports it (notices()). Not parseable as JSON: returned
  unchanged (the parser reports it).
fingerprint(): SHA-256 over the session's sorted placeholder table - equal for two sessions that mask the same
texts the same way (the batch path compares it between submitting and fetching; the table itself is never stored).
Errors and notices never name a term or a value - only the kind."""
from __future__ import annotations

import hashlib
import json
import logging

from .placeholder import Placeholder
from .pseudonym_answer_error import PseudonymAnswerError
from .pseudonym_term import PseudonymTerm
from .sensitive_patterns import SensitivePatterns
from .sensitive_span import SensitiveSpan

log = logging.getLogger("papierkram.documents.pseudonym")


class PseudonymSession:
    def __init__(self, terms: tuple[PseudonymTerm, ...], patterns: SensitivePatterns, label: str = "",
                 unmasked: str = ""):
        self._terms = terms
        self._patterns = patterns
        self.label = label                       # the case in error messages (file name, 'Einordnung 3')
        self._unmasked = unmasked                # what goes out unmasked (system text): terms there are no guess
        self._by_original: dict[tuple[str, str, str], str] = {}   # (kind, term or string, "term"|"")
        self._by_placeholder: dict[tuple[str, int], str] = {}
        self._counters: dict[str, int] = {}
        self.replacements = 0
        self.by_kind: dict[str, int] = {}
        self.unsent: list[str] = []              # kinds of protected terms the answer named, the call never sent
        self.unknown: list[str] = []             # placeholders ('PERSON-7') the answer named, the call never sent

    # --- outgoing ----------------------------------------------------------------------------------
    def mask(self, text: str, patterns: bool = True) -> str:
        """patterns False: only the listed terms (the program's own system text: its example numbers stay)"""
        spans = self._chosen(self._finds(text, patterns))
        out, at = [], 0
        for span in spans:
            out += [text[at:span.start], self._placeholder(span.kind, text[span.start:span.end], span.same)]
            at = span.end
            self.replacements += 1
            self.by_kind[span.kind] = self.by_kind.get(span.kind, 0) + 1
        out.append(text[at:])
        return "".join(out)

    def _finds(self, text: str, patterns: bool = True) -> list[SensitiveSpan]:
        spans = [SensitiveSpan(m.start(), m.end(), t.kind, t.rank, t.same) for t in self._terms
                 for m in t.regex.finditer(text) if m.end() > m.start()]
        return spans + self._patterns.find(text) if patterns else spans

    @staticmethod
    def _chosen(spans: list[SensitiveSpan]) -> list[SensitiveSpan]:
        """non-overlapping, longest first, then rank, then position"""
        taken: list[SensitiveSpan] = []
        for span in sorted(spans, key=lambda s: (-s.length, s.rank, s.start)):
            if all(span.end <= t.start or span.start >= t.end for t in taken):
                taken.append(span)
        return sorted(taken, key=lambda s: s.start)

    def _placeholder(self, kind: str, original: str, same: str = "") -> str:
        key = (kind, same, "term") if same else (kind, original, "")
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

    def fingerprint(self) -> str:
        """SHA-256 hex over the sorted placeholder table (placeholder -> original); never the table itself"""
        table = sorted((kind, number, original) for (kind, number), original in self._by_placeholder.items())
        return hashlib.sha256(json.dumps(table, ensure_ascii=True).encode("ascii")).hexdigest()

    # --- answer -------------------------------------------------------------------------------------
    def reveal(self, text: str, strict: bool = True) -> str:
        def back(m) -> str:
            key = (m.group(1), int(m.group(2)))
            if key not in self._by_placeholder:
                if not strict:
                    name = f"{m.group(1)}-{m.group(2)}"
                    if name not in self.unknown:
                        self.unknown.append(name)
                    return m.group(0)
                raise PseudonymAnswerError(f"{self.label}: Antwort der API enthält den Platzhalter {m.group(1)}-"
                                           f"{m.group(2)}, den der Aufruf nicht gesendet hat - nichts gespeichert")
            return self._by_placeholder[key]
        return Placeholder.FOUND.sub(back, text)

    def reveal_json(self, raw: str) -> str:
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw
        return json.dumps(self.reveal_data(data), ensure_ascii=False)

    def reveal_data(self, data, strict: bool = True):
        """a parsed JSON answer with every string value revealed (keys untouched); notices as reveal_json"""
        self._check_guess(data)
        return self._walk(data, strict)

    def _walk(self, value, strict: bool = True):
        if isinstance(value, str):
            return self.reveal(value, strict)
        if isinstance(value, list):
            return [self._walk(v, strict) for v in value]
        if isinstance(value, dict):
            return {k: self._walk(v, strict) for k, v in value.items()}
        return value

    def _check_guess(self, data) -> None:
        texts = list(self._strings(data))
        for term in self._terms:
            if any(term.regex.search(Placeholder.FOUND.sub(" ", t)) for t in texts) \
                    and not term.regex.search(self._unmasked) and term.kind not in self.unsent:
                self.unsent.append(term.kind)
                log.warning("%s: %s", self.label, self.notice(term.kind))

    @staticmethod
    def notice(kind: str) -> str:
        """the notice for an answer naming a protected term of this kind that the call did not send"""
        return (f"Antwort nennt einen geschützten Begriff (Art {kind}), der nicht gesendet wurde - mögliche Lücke "
                "der Maskierung oder vom Modell erschlossen")

    @classmethod
    def notices(cls, kinds) -> list[str]:
        """the run's notices: one line per kind with the number of answers naming one (never a term)"""
        counted: dict[str, int] = {}
        for kind in kinds:
            counted[kind] = counted.get(kind, 0) + 1
        return [f"{cls.notice(kind)}: {n} Antwort(en)" for kind, n in counted.items()]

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
