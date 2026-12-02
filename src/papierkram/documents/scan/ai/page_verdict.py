"""What the paid opinions of one page add up to - the one place REVIEW, FILE, GROUP and SPINE ask.

Opinions: the cheap check (PageCheck), the reader's reading (role 'lesen', PagePrompt.VERSION - the last such one)
and the verification reading (role 'klaeren', VerifyPrompt.VERSION, made after that reader reading - a second,
differently framed call of the same strong model). Older readings (other prompt versions, a former second
reading by another model) are history and ignored.

reading(record): the reading of record (transcript, fields, rotation): the reader's, unless the reader saw
nothing (leer/sichtschutz/unklar) and only the verification found content (inhalt/trenner) - then the
verification's. Content never flips away silently.

kind(record): the class. The record reading's art, but never empty when another opinion saw content: reader and
verification disagree on 'is anything there' -> the record reading is the content side, or 'unklar' when the
other side is only unsure; the check said 'inhalt' and the reader says empty without a verification ->
'unklar'. A check 'inhalt' that the reader AND the verification overrule counts as empty (measured 2026-12-02:
Haiku called 28 of 86 probably-empty pages content that Opus called blank, all inspected were show-through;
Haiku never called a content page empty). No paid opinion: the check's art, else the local class.

doubt(record) -> German reason or "": the page is 'unklar für Gunnar' (review page, the document's scan_hinweis)
when the two readings disagree (class, separator label, numbers - ReadingComparison), when the class is 'unklar',
or when a check/reader disagreement is unresolved. A content page stays content; doubt only flags it."""
from __future__ import annotations

from .page_prompt import PagePrompt
from .reading_comparison import ReadingComparison
from .verify_prompt import VerifyPrompt

EMPTY = ("leer", "sichtschutz")
SEEN = ("inhalt", "trenner")


class PageVerdict:
    @staticmethod
    def reader(record):
        """the current reader reading (last role 'lesen' of PagePrompt.VERSION) or None"""
        return next((r for r in reversed(record.readings)
                     if r.role == "lesen" and r.prompt_version == PagePrompt.VERSION), None)

    @classmethod
    def verification(cls, record):
        """the current verification: role 'klaeren' of VerifyPrompt.VERSION after the current reader reading"""
        first = cls.reader(record)
        if first is None:
            return None
        readings = list(record.readings)
        after = readings[max(i for i, r in enumerate(readings) if r is first) + 1:]
        return next((r for r in reversed(after) if r.role == "klaeren" and r.prompt_version == VerifyPrompt.VERSION),
                    None)

    @classmethod
    def reading(cls, record):
        first, second = cls.reader(record), cls.verification(record)
        if first is not None and second is not None and first.art not in SEEN and second.art in SEEN:
            return second
        return first

    @classmethod
    def kind(cls, record) -> str:
        first, second = cls.reader(record), cls.verification(record)
        if first is None:
            return record.check.art if record.check is not None else record.local.kind
        chosen = cls.reading(record)
        if second is not None:
            other = second if chosen is first else first
            if chosen.art in EMPTY and other.art not in EMPTY:
                return "unklar"
            return chosen.art
        if chosen.art in EMPTY and record.check is not None and record.check.art == "inhalt":
            return "unklar"
        return chosen.art

    @classmethod
    def rotation(cls, record) -> int:
        chosen = cls.reading(record)
        return chosen.rotation if chosen is not None else (record.local.rotation or 0)

    @classmethod
    def doubt(cls, record) -> str:
        first, second = cls.reader(record), cls.verification(record)
        reasons = ReadingComparison(first, second).flags() if first is not None and second is not None else []
        if cls.kind(record) == "unklar" and not reasons:
            if first is not None and first.art in EMPTY and record.check is not None and record.check.art == "inhalt":
                reasons.append("die Prüfung sah Inhalt, die Lesung nicht")
            else:
                reasons.append("nicht sicher, ob die Seite Inhalt trägt")
        return "; ".join(reasons)
