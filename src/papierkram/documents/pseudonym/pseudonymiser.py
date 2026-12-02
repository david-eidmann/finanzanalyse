"""The pseudonymiser of every API call that sends only text (ClaudeTranscriber: the header-only call on a
locally read text - mail conversations and Office/table/HTML types -, the transcription of a .txt file, the
name classification call). Always on: without a term list only the patterns apply.

from_config never raises: a broken [pseudonym] or [privat] table gives a pseudonymiser whose session()
raises PseudonymError - every text call of the run is refused and listed as a failure, image and PDF calls
are not affected (fail closed). session() makes the per-call mapping (PseudonymSession); an internal error
while masking is a PseudonymError too (mask_all), so a text that could not be masked is never sent.
mask_request() is the one way a text-only request is masked (ClaudeTranscriber's text calls, the grouping of
'scan lauf'): system texts with the listed terms only, user texts with terms and patterns, the note in front
of the last user text - all in one session.

NOTE: the note the model gets in front of a pseudonymised text (what the placeholders are, copy them
verbatim, never guess). It is added after masking (its own example placeholders stay as they are)."""
from __future__ import annotations

import logging

from .pseudonym_error import PseudonymError
from .pseudonym_session import PseudonymSession
from .pseudonym_terms import PseudonymTerms
from .sensitive_patterns import SensitivePatterns

log = logging.getLogger("papierkram.documents.pseudonym")

NOTE = """\
Datenschutz: In diesem Text sind Namen, Anschriften, Firmen, Mailadressen und Nummern durch Platzhalter \
in eckigen Klammern ersetzt, z. B. [PERSON-1], [VORNAME-1], [NACHNAME-1], [ORT-2], [FIRMA-1], [MAIL-3]@firma.de, \
[IBAN-1], [TEL-1], [NUMMER-4]. Gleicher Platzhalter = gleicher Name oder gleiche Nummer. Übernimm einen \
Platzhalter wörtlich mit Klammern in die Felder, wo der Name oder die Nummer stünde (z. B. „Rechnung Nr. \
[NUMMER-4]“, absender „[FIRMA-1]“), und versuche nie zu erraten, wofür er steht; erfinde keine Platzhalter. \
Daten, Beträge und Jahreszahlen sind unverändert."""


class Pseudonymiser:
    def __init__(self, terms: PseudonymTerms | None = None, broken: str = ""):
        self.terms = terms or PseudonymTerms()
        self.broken = broken                 # why no text call may go out ('' = ready)
        self._patterns = SensitivePatterns()

    @classmethod
    def from_config(cls, config) -> "Pseudonymiser":
        try:
            return cls(PseudonymTerms.from_config(config))
        except PseudonymError as e:
            log.warning("pseudonymiser not ready - every text call is refused: %s", e)
            return cls(broken=str(e))

    @property
    def term_count(self) -> int:
        return len(self.terms)

    def session(self, label: str, unmasked: str = "") -> PseudonymSession:
        if self.broken:
            raise PseudonymError(f"{label}: Pseudonymisierung nicht möglich ({self.broken}) - nichts gesendet; "
                                 "settings.toml [pseudonym]/[privat] prüfen")
        return PseudonymSession(self.terms.terms, self._patterns, label, unmasked)

    @staticmethod
    def mask_all(session: PseudonymSession, texts: tuple[str, ...], system: int = 0) -> tuple[str, ...]:
        """the texts masked in one session, the first `system` of them (the program's system text) with the
        listed terms only; any internal error is a PseudonymError (nothing is sent)"""
        try:
            return tuple(session.mask(t, patterns=i >= system) for i, t in enumerate(texts))
        except Exception as e:      # noqa: BLE001 - fail closed: an unmasked text must never go out
            log.error("pseudonymisation failed for %s", session.label, exc_info=e)
            raise PseudonymError(f"{session.label}: Pseudonymisierung gescheitert ({type(e).__name__}) - nichts "
                                 "gesendet") from None

    def mask_request(self, label: str, system: tuple[str, ...], user: tuple[str, ...])             -> tuple[PseudonymSession, tuple[str, ...], tuple[str, ...]]:
        """one session for the call -> (session, masked system texts, masked user texts with the note in front of
        the last one); PseudonymError when the pseudonymiser cannot run or masking fails (nothing may be sent)"""
        session = self.session(label)
        masked = self.mask_all(session, tuple(system) + tuple(user), system=len(system))
        system_out, user_out = masked[:len(system)], list(masked[len(system):])
        if user_out:
            user_out[-1] = self.with_note(user_out[-1])
        log.info("%s: pseudonymised (%d replacements, %d placeholders)", label, session.replacements,
                 session.placeholders)
        return session, system_out, tuple(user_out)

    @staticmethod
    def with_note(masked: str) -> str:
        return f"{NOTE}\n\n{masked}"
