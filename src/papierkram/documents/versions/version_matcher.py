"""Which files of the archive are the same paper - linked automatically only when certain
(docs/archiv.md, Fassungen). Everything else that looks alike is at most listed.

LINK ("sicher dasselbe Papier") when ALL of these hold:
- the texts are nearly identical: word similarity (TextSimilarity.words) >= WORDS_LINK, both texts
  have at least MIN_WORDS words, and no word is replaced (WordDifference: words only on one side - a
  stamp, a note - are allowed, a word on each side that is no misread of the other is not: another
  addressee, 'Zahlungserinnerung' instead of 'Rechnung');
- the numbers agree: one side's numbers (PaperText: full dates, amounts, invoice numbers) are all in
  the other's, and at least MIN_NUMBERS are shared;
- nothing both sides state differs: sender (SenderKey), document date, amount, faellig, frist, page
  count (header 'seiten', else the transcript's page markers - unknown on one side is not certain),
  the kind words of title and first lines (PaperKind: Mahnung, Erinnerung, Gutschrift, Korrektur,
  Storno), and every reference value of either side appears in the other's references or text;
- both have a document date and a sender - unless the text fingerprints (textabdruck) are equal: then
  a missing date or sender is no doubt, and MIN_NUMBERS does not apply (a text layer without numbers).
POSSIBLE ("mögliche Dublette", only listed, never linked): a shared sender or strong reference (or the
same textabdruck), no two different dates, amounts or a conflicting reference, word similarity >=
WORDS_POSSIBLE and number similarity (Jaccard) >= NUMBERS_POSSIBLE, but a LINK condition is missing -
the reason names it. Monthly invoices of one sender (other date, other invoice number) are therefore
neither linked nor listed.

Never compared: two files of the same version group, and a pair Gunnar separated (nicht_fassung_von).

Measured on the review's look-alikes (two orders of one day, reminder vs. invoice, credit note,
correction, two tickets, two receipts, one letter to two persons, yearly invoices with one datum): none
is linked. Scan against digital original (tests, trial: 98-100 % words, 100 % numbers): linked.

Cost: pairs are built by blocking - same fingerprint, same document date, and for a file without a
date the files sharing a strong reference or the folded sender. Sender, dates, amounts and
references are checked first; only the pairs left get their transcripts loaded (once per file) and
compared. focus: only pairs with at least one of these ids (the files an intake just stored)."""
from __future__ import annotations

import datetime as dt
from itertools import combinations
from typing import Callable, Iterable, Iterator

from .pair_verdict import PairVerdict
from .paper_kind import PaperKind
from .paper_text import PaperText
from .reference_key import ReferenceKey
from .sender_key import SenderKey
from .text_similarity import TextSimilarity
from .version_candidate import VersionCandidate
from .word_difference import WordDifference


class VersionMatcher:
    WORDS_LINK = 0.95
    MIN_WORDS = 40
    MIN_NUMBERS = 3
    WORDS_POSSIBLE = 0.80
    NUMBERS_POSSIBLE = 0.80
    PROGRESS_PAIRS = 2000      # progress rhythm: pairs checked cheaply / texts compared
    PROGRESS_TEXTS = 25

    def __init__(self, candidates: Iterable[VersionCandidate], transcripts: Callable[[list[str]], dict[str, str]]):
        self.candidates = list(candidates)
        self.transcripts = transcripts      # ids -> transcript (ArchiveRepository.transcripts)
        self.pairs_checked = 0              # pairs that passed blocking
        self.texts_compared = 0             # pairs whose transcripts were compared

    def verdicts(self, focus: Iterable[str] | None = None,
                 progress: Callable[[int, int | None], None] | None = None) -> list[PairVerdict]:
        """progress(done, total), if given: while the pairs are blocked and checked cheaply total is None
        and done the pairs checked so far (every PROGRESS_PAIRS pairs and at the end of that phase), then
        done of total text comparisons (every PROGRESS_TEXTS and at the end). An exception raised by
        progress ends the run (cancel) - nothing is written here either way."""
        focus = set(focus) if focus is not None else None
        report = progress or (lambda done, total: None)
        result, survivors = [], []
        for a, b in self._pairs(focus):
            self.pairs_checked += 1
            if self.pairs_checked % self.PROGRESS_PAIRS == 0:
                report(self.pairs_checked, None)
            if a.group == b.group or a.separated_from(b):
                continue
            if self._may_match(a, b):
                survivors.append((a, b))
        report(self.pairs_checked, None)
        report(0, len(survivors))
        self._read([c for pair in survivors for c in pair])
        for done, (a, b) in enumerate(survivors, 1):
            self.texts_compared += 1
            verdict = self._judge(a, b)
            if verdict is not None:
                result.append(verdict)
            if done % self.PROGRESS_TEXTS == 0 or done == len(survivors):
                report(done, len(survivors))
        return sorted(result, key=lambda v: (v.kind != PairVerdict.LINK, v.first.path, v.second.path))

    # --- blocking ------------------------------------------------------------------------------------
    def _pairs(self, focus: set[str] | None) -> Iterator[tuple[VersionCandidate, VersionCandidate]]:
        seen: set[tuple[str, str]] = set()

        def pair(a: VersionCandidate, b: VersionCandidate):
            if a.sha256 == b.sha256 or (focus is not None and a.sha256 not in focus and b.sha256 not in focus):
                return None
            key = tuple(sorted((a.sha256, b.sha256)))
            if key in seen:
                return None
            seen.add(key)
            return (a, b) if (a.document.path, a.sha256) <= (b.document.path, b.sha256) else (b, a)

        by_fingerprint: dict[str, list[VersionCandidate]] = {}
        by_date: dict[dt.date, list[VersionCandidate]] = {}
        by_block: dict[str, list[VersionCandidate]] = {}
        for c in self.candidates:
            if c.fingerprint:
                by_fingerprint.setdefault(c.fingerprint, []).append(c)
            if c.document.document_date is not None:
                by_date.setdefault(c.document.document_date, []).append(c)
            for key in c.blocks():
                by_block.setdefault(key, []).append(c)
        for bucket in [*by_fingerprint.values(), *by_date.values()]:
            if focus is not None and not any(c.sha256 in focus for c in bucket):
                continue
            for a, b in combinations(bucket, 2):
                found = pair(a, b)
                if found:
                    yield found
        for a in self.candidates:
            if a.document.document_date is not None:
                continue
            for key in a.blocks():
                for b in by_block[key]:
                    found = pair(a, b)
                    if found:
                        yield found

    # --- checks --------------------------------------------------------------------------------------
    @staticmethod
    def _same_fingerprint(a: VersionCandidate, b: VersionCandidate) -> bool:
        return bool(a.fingerprint) and a.fingerprint == b.fingerprint

    @classmethod
    def _may_match(cls, a: VersionCandidate, b: VersionCandidate) -> bool:
        """the cheap part: a shared sender, strong reference or textabdruck, and no two different dates
        or amounts"""
        da, db = a.document, b.document
        if not (SenderKey.matches(a.sender, b.sender) or cls._shared(a, b) or cls._same_fingerprint(a, b)):
            return False
        return not (cls._differ(da.document_date, db.document_date) or cls._differ(da.amount_cents, db.amount_cents))

    @staticmethod
    def _differ(x, y) -> bool:
        """both sides state a value and it is not the same"""
        return x is not None and y is not None and x != y

    @staticmethod
    def _shared(a: VersionCandidate, b: VersionCandidate) -> set[str]:
        return {k for k in a.references & b.references if ReferenceKey.is_strong(k)}

    @staticmethod
    def _conflict(a: VersionCandidate, b: VersionCandidate) -> str | None:
        """a reference value of either side that the other neither lists nor prints"""
        for x, y in ((a, b), (b, a)):
            for key in sorted(x.references):
                if key not in y.references and not y.text.contains(key):
                    return key
        return None

    def _judge(self, a: VersionCandidate, b: VersionCandidate) -> PairVerdict | None:
        if self._conflict(a, b) is not None:
            return None
        da, db = a.document, b.document
        words, numbers = TextSimilarity.words(a.text, b.text), TextSimilarity.numbers(a.text, b.text)
        same_fingerprint = self._same_fingerprint(a, b)
        missing = self._doubts(a, b, words, same_fingerprint)
        similar = f"Text {self._percent(words)}, Zahlen {self._percent(numbers)}"
        if not missing:
            head = "gleicher Textabdruck" if same_fingerprint else "Absender"
            day = f", Datum {da.document_date:%d.%m.%Y}" if da.document_date else ""
            return PairVerdict(da, db, PairVerdict.LINK, f"{head}{day}, {similar}", words, numbers)
        if words >= self.WORDS_POSSIBLE and numbers >= self.NUMBERS_POSSIBLE:
            return PairVerdict(da, db, PairVerdict.POSSIBLE, f"{similar}; nicht sicher: {', '.join(missing)}",
                               words, numbers)
        return None

    def _doubts(self, a: VersionCandidate, b: VersionCandidate, words: float, same_fingerprint: bool) -> list[str]:
        """why the pair is not certainly the same paper ([] = certain)"""
        da, db = a.document, b.document
        doubts = []
        if a.sender and b.sender and not SenderKey.matches(a.sender, b.sender):
            doubts.append("anderer Absender")
        elif not same_fingerprint and not (a.sender and b.sender):
            doubts.append("Absender fehlt")
        if not same_fingerprint and (da.document_date is None or db.document_date is None):
            doubts.append("Datum fehlt")
        if self._differ(da.due_date, db.due_date):
            doubts.append("anderes Fälligkeitsdatum")
        if self._differ(da.deadline, db.deadline):
            doubts.append("andere Frist")
        pages_a, pages_b = da.pages or a.text.pages, db.pages or b.text.pages
        if pages_a is None or pages_b is None:
            doubts.append("Seitenzahl unbekannt")
        elif pages_a != pages_b:
            doubts.append(f"{pages_a} gegen {pages_b} Seiten")
        kinds = PaperKind.of(da.title, a.text) ^ PaperKind.of(db.title, b.text)
        if kinds:
            doubts.append(f"nur eines ist {'/'.join(sorted(kinds))}")
        if min(a.text.word_count, b.text.word_count) < self.MIN_WORDS:
            doubts.append(f"zu kurz (unter {self.MIN_WORDS} Wörtern)")
        if words < self.WORDS_LINK:
            doubts.append(f"Text nur {self._percent(words)} gleich")
        difference = WordDifference.of(a.text.words, b.text.words)
        if difference.replaced:
            doubts.append(f"andere Wörter ({self._sample(difference.only_first)} / "
                          f"{self._sample(difference.only_second)})")
        only_a, only_b = a.text.numbers - b.text.numbers, b.text.numbers - a.text.numbers
        if only_a and only_b:
            doubts.append(f"andere Zahlen ({self._sample(sorted(only_a))} / {self._sample(sorted(only_b))})")
        if not same_fingerprint and len(a.text.numbers & b.text.numbers) < self.MIN_NUMBERS:
            doubts.append(f"weniger als {self.MIN_NUMBERS} gemeinsame Zahlen")
        return doubts

    @staticmethod
    def _sample(values) -> str:
        values = list(values)
        return ", ".join(values[:3]) + (" …" if len(values) > 3 else "")

    @staticmethod
    def _percent(value: float) -> str:
        return f"{int(value * 100)} %"     # rounded down: 94.9 % never reads as 95 %

    def _read(self, candidates: list[VersionCandidate]) -> None:
        """load the transcripts of the candidates that have none yet (one query)"""
        wanted = list(dict.fromkeys(c.sha256 for c in candidates if c.text is None))
        texts = self.transcripts(wanted) if wanted else {}
        for c in candidates:
            if c.text is None:
                c.text = PaperText.of(texts.get(c.sha256, ""))
