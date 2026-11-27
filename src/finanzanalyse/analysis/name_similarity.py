"""Whether two normalised names (NameNormalizer.normalize) plausibly denote the same payee.
Used only where another fact already links them (the same IBAN or creditor id): it decides whether
that account is one payee's or an aggregator account shared by unrelated payees.

Related when one of:
  same letters without blanks              'holz lautenschlager' / 'holzlautenschlager'
  close spelling (ratio >= 0.85)           'holzwerk delp' / 'holzwerg delp'
  all words of the shorter in the longer   'tegut' / 'tegut gute lebens'
  at least two of their words shared and they make up half of all words
                                           'stadt gros umstadt abt' / 'stadt gros umstadt stadtkasse'
  an acronym of consecutive words          'rmv servicegesellschaft' / 'rhein main verkehrsverbund ...'
"""
from __future__ import annotations

from difflib import SequenceMatcher


class NameSimilarity:
    RATIO = 0.85

    def related(self, a: str, b: str) -> bool:
        return self.reason(a, b) is not None

    def reason(self, a: str, b: str) -> str | None:
        """German reason why the names are related, None when they are not"""
        ca, cb = a.replace(" ", ""), b.replace(" ", "")
        if not ca or not cb:
            return None
        if ca == cb:
            return "gleiche Schreibung"
        if SequenceMatcher(None, ca, cb, autojunk=False).ratio() >= self.RATIO:
            return "ähnliche Schreibung"
        ta, tb = a.split(), b.split()
        short, long_ = (ta, tb) if len(ca) <= len(cb) else (tb, ta)
        if len("".join(short)) >= 4 and set(short) <= set(long_):
            return "alle Wörter enthalten"
        sa, sb = {t for t in ta if len(t) >= 3}, {t for t in tb if len(t) >= 3}
        shared = sa & sb
        if len(shared) >= 2 and len(shared) * 2 >= len(sa | sb):
            return "gemeinsame Wörter"
        if self._acronym(ta, tb) or self._acronym(tb, ta):
            return "Abkürzung"
        return None

    @staticmethod
    def _acronym(words: list[str], other: list[str]) -> bool:
        """a word of 3-5 letters of one name equals the initials of consecutive words of the other"""
        initials = "".join(w[0] for w in other)
        return any(3 <= len(w) <= 5 and w.isalpha() and w in initials and w not in other for w in words)
