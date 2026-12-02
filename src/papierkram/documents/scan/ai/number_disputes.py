"""The disputed numbers of a page: the numbers (digit groups, ReadingComparison.NUMBER) of the reader's and the
verification's transcript are aligned in reading order by their digits (difflib); a block where they differ
gives disputes - pairs side by side ('30.11.199' / '30.11.1993'), a number only one reading has stands alone.
Only disputes that carry a number of ReadingComparison.number_difference (compared by digits, as a multiset)
are kept, so a page has disputes exactly when the comparison flags 'Zahlen weichen ab' (a number that merely
moved is no dispute). Deterministic: the same two transcripts give the same disputes, which is what lets a
cached tie-break (PageTieBreak) be matched to them again."""
from __future__ import annotations

import difflib
import re
from collections import Counter

from .number_dispute import NumberDispute
from .reading_comparison import NUMBER

CONTEXT = 70        # characters of the line shown on each side of the number


class NumberDisputes:
    @classmethod
    def of(cls, first_text: str, second_text: str) -> list[NumberDispute]:
        a = [(m.group(), m.span()) for m in NUMBER.finditer(first_text or "")]
        b = [(m.group(), m.span()) for m in NUMBER.finditer(second_text or "")]
        keys_a = [NumberDispute.digits(v) for v, _ in a]
        keys_b = [NumberDispute.digits(v) for v, _ in b]
        only_a = Counter(keys_a) - Counter(keys_b)
        only_b = Counter(keys_b) - Counter(keys_a)
        if not only_a and not only_b:
            return []
        pairs = []
        matcher = difflib.SequenceMatcher(None, keys_a, keys_b, autojunk=False)
        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                continue
            left, right = list(range(i1, i2)), list(range(j1, j2))
            for k in range(max(len(left), len(right))):
                pairs.append((left[k] if k < len(left) else None, right[k] if k < len(right) else None))
        disputes = []
        for i, j in pairs:
            ka = keys_a[i] if i is not None else None
            kb = keys_b[j] if j is not None else None
            if ka is not None and ka == kb:
                continue
            counts = (ka is not None and only_a[ka] > 0, kb is not None and only_b[kb] > 0)
            if not any(counts):
                continue
            if counts[0]:
                only_a[ka] -= 1
            if counts[1]:
                only_b[kb] -= 1
            disputes.append(NumberDispute(
                nr=len(disputes) + 1,
                first=a[i][0] if i is not None else None, second=b[j][0] if j is not None else None,
                first_span=a[i][1] if i is not None else None, second_span=b[j][1] if j is not None else None,
                first_line=cls._line(first_text, a[i][1]) if i is not None else "",
                second_line=cls._line(second_text, b[j][1]) if j is not None else ""))
        return disputes

    @staticmethod
    def _line(text: str, span: tuple[int, int]) -> str:
        start = text.rfind("\n", 0, span[0]) + 1
        end = text.find("\n", span[1])
        end = len(text) if end < 0 else end
        start, end = max(start, span[0] - CONTEXT), min(end, span[1] + CONTEXT)
        return re.sub(r"\s+", " ", text[start:end]).strip()
