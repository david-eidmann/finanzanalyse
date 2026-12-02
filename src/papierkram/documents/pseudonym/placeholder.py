"""The placeholders of a pseudonymised text call: '[KIND-n]', e.g. '[PERSON-1]', '[NUMMER-3]'.

KIND says what stood there (the model needs it: a person, a place, a number ...), n counts per kind
within ONE call (PseudonymSession) - the same string gets the same placeholder throughout the call, so the
model sees that a person appears twice; the next call starts again at 1 (no table links two calls).
Short, upper case with a hyphen in square brackets: practically never in real text (a literal one in the
text is masked itself, kind TEXT, so it comes back unchanged).

FOUND finds a placeholder in an answer also when the model dropped or changed the brackets ('PERSON-1',
'<PERSON-1>', '⟨PERSON-1⟩'); the brackets it wrote are part of the match, so the mapped-back value does
not keep them. Case-sensitive on purpose: 'Ort-1' in German text is no placeholder."""
from __future__ import annotations

import re


class Placeholder:
    FIRST_NAME, FAMILY_NAME, PERSON, COMPANY, PLACE, TERM = "VORNAME", "NACHNAME", "PERSON", "FIRMA", "ORT", "BEGRIFF"
    MAIL, IBAN, BIC, PHONE, TAX, SOCIAL, HEALTH, BIRTH, PLATE, NUMBER, TEXT = (
        "MAIL", "IBAN", "BIC", "TEL", "STEUER", "SVNR", "KVNR", "GEBURT", "KFZ", "NUMMER", "TEXT")
    KINDS = (FIRST_NAME, FAMILY_NAME, PERSON, COMPANY, PLACE, TERM, MAIL, IBAN, BIC, PHONE, TAX, SOCIAL, HEALTH,
             BIRTH, PLATE, NUMBER, TEXT)
    _KIND = "|".join(sorted(KINDS, key=len, reverse=True))
    FOUND = re.compile(rf"(?:[\[⟨<«]\s*)?(?<![A-Za-z0-9_])({_KIND})-(\d{{1,4}})(?![0-9])(?:\s*[\]⟩>»])?")
    LITERAL = re.compile(rf"\[(?:{_KIND})-\d{{1,4}}\]|(?<![A-Za-z0-9_])(?:{_KIND})-\d{{1,4}}(?![0-9])")

    @staticmethod
    def text(kind: str, number: int) -> str:
        return f"[{kind}-{number}]"
