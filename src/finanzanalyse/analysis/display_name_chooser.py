"""The display name of a group of bookings: the most frequent cleaned spelling, written the way a
mixed-case spelling of it has it when there is one (proper casing beats all capitals)."""
from __future__ import annotations

from collections import Counter

from .name_normalizer import NameNormalizer


class DisplayNameChooser:
    def __init__(self, normalizer: NameNormalizer):
        self.normalizer = normalizer

    def choose(self, spellings: Counter) -> str:
        variants: dict[str, Counter] = {}            # casefolded clean spelling -> Counter((mixed, clean))
        for raw, count in spellings.items():
            clean = self.normalizer.display(raw)
            if clean:
                mixed = any(c.islower() for c in raw) and any(c.isupper() for c in raw)
                variants.setdefault(clean.casefold(), Counter())[(mixed, clean)] += count
        if not variants:
            return ""
        best = min(variants, key=lambda k: (-sum(variants[k].values()), k))
        return min(variants[best].items(), key=lambda item: (not item[0][0], -item[1], item[0][1]))[0][1]
