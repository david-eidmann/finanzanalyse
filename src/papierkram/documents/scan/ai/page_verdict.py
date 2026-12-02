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
or when a check/reader disagreement is unresolved. A content page stays content; doubt only flags it.

Tie-break ('Drittlesung', TieBreakPrompt, cached as PageRecord.tie_breaks): when the reader reading is of record
and the two readings dispute numbers (NumberDisputes), the current tie-break (its basis = the two current
transcripts, TieBreakPrompt.VERSION) settles them (TieBreakSettlement): reading(record) is then the reader
reading with the settled transcript; doubt() no longer names 'Zahlen weichen ab' but only the places still open
(both alternatives named); settled(record) - every dispute settled - and note() 'per Drittlesung geklärt'.
raw_reading(record): the reading of record WITHOUT the tie-break - what the grouping is given, so that a
tie-break never changes a grouping window's input (its cache key) and never costs a regrouping."""
from __future__ import annotations

from dataclasses import replace

from .number_disputes import NumberDisputes
from .page_prompt import PagePrompt
from .reading_comparison import ReadingComparison
from .tie_break_prompt import TieBreakPrompt
from .tie_break_settlement import TieBreakSettlement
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
    def raw_reading(cls, record):
        """the reading of record before any tie-break (the grouping's input)"""
        first, second = cls.reader(record), cls.verification(record)
        if first is not None and second is not None and first.art not in SEEN and second.art in SEEN:
            return second
        return first

    @classmethod
    def reading(cls, record):
        chosen = cls.raw_reading(record)
        settlement = cls.settlement(record)
        if settlement is None or settlement.text == chosen.text:
            return chosen
        return replace(chosen, answer={**chosen.answer, "transkript": settlement.text})

    @classmethod
    def disputes(cls, record) -> list:
        """the disputed numbers (NumberDisputes) when the reader reading is of record and a verification exists"""
        first, second = cls.reader(record), cls.verification(record)
        if first is None or second is None or cls.raw_reading(record) is not first:
            return []
        return NumberDisputes.of(first.text, second.text)

    @classmethod
    def tie_break(cls, record):
        """the current tie-break (current prompt version, made for exactly the current two transcripts) or None"""
        first, second = cls.reader(record), cls.verification(record)
        if first is None or second is None:
            return None
        basis = TieBreakPrompt.basis(first.text, second.text)
        return next((t for t in reversed(getattr(record, "tie_breaks", ()))
                     if t.prompt_version == TieBreakPrompt.VERSION and t.basis == basis), None)

    @classmethod
    def settlement(cls, record) -> TieBreakSettlement | None:
        tie_break = cls.tie_break(record)
        if tie_break is None or not cls.disputes(record):
            return None
        return TieBreakSettlement(cls.reader(record).text, cls.verification(record).text, tie_break)

    @classmethod
    def settled(cls, record) -> bool:
        """a tie-break settled every disputed number of the page"""
        settlement = cls.settlement(record)
        return settlement is not None and settlement.settled

    @classmethod
    def note(cls, record) -> str:
        return "per Drittlesung geklärt" if cls.settled(record) else ""

    @classmethod
    def kind(cls, record) -> str:
        first, second = cls.reader(record), cls.verification(record)
        if first is None:
            return record.check.art if record.check is not None else record.local.kind
        chosen = cls.raw_reading(record)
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
        chosen = cls.raw_reading(record)
        return chosen.rotation if chosen is not None else (record.local.rotation or 0)

    @classmethod
    def doubt(cls, record) -> str:
        first, second = cls.reader(record), cls.verification(record)
        settlement = cls.settlement(record)
        reasons = (ReadingComparison(first, second).flags(numbers=settlement is None)
                   if first is not None and second is not None else [])
        if settlement is not None:
            reasons += settlement.open_flags()
        if cls.kind(record) == "unklar" and not reasons:
            if first is not None and first.art in EMPTY and record.check is not None and record.check.art == "inhalt":
                reasons.append("die Prüfung sah Inhalt, die Lesung nicht")
            else:
                reasons.append("nicht sicher, ob die Seite Inhalt trägt")
        return "; ".join(reasons)
