"""A compiled keyword list of the rule file.

'word' matches the whole word, 'word*' the start of a word, 'two words' the phrase (whitespace
between the words may vary); all case-insensitive. Single words are looked up in the word set of
a TokenizedText (fast on long bodies); a phrase is searched with its own regex, and only when
all its words occur in the text."""
from __future__ import annotations

import bisect
import re

from .tokenized_text import TokenizedText


class KeywordMatcher:
    def __init__(self, keywords: list[str]):
        self.whole: dict[str, str] = {}       # lowercase word -> keyword as written
        self.prefixes: list[tuple[str, str]] = []
        self.phrases: list[tuple[frozenset[str], re.Pattern]] = []
        for kw in sorted({k.strip() for k in keywords if k.strip()}):
            prefix = kw.endswith("*")
            words = kw.rstrip("*").split()
            if len(words) == 1 and TokenizedText.WORD.fullmatch(words[0]):
                if prefix:
                    self.prefixes.append((words[0].lower(), kw))
                else:
                    self.whole[words[0].lower()] = kw
            else:
                body = r"\s+".join(re.escape(w) for w in words)
                pattern = re.compile(rf"(?<!\w){body}" + ("" if prefix else r"(?!\w)"), re.IGNORECASE)
                tokens = TokenizedText.WORD.findall(" ".join(words).lower())
                required = frozenset(tokens[:-1] if prefix else tokens)  # the last word may be cut
                self.phrases.append((required, pattern))

    def __bool__(self) -> bool:
        return bool(self.whole or self.prefixes or self.phrases)

    def first(self, text: TokenizedText) -> str | None:
        """a matching keyword (as written in the rule file), or None"""
        hits = self.whole.keys() & text.words
        if hits:
            return self.whole[min(hits)]
        words = text.sorted_words
        for prefix, kw in self.prefixes:
            i = bisect.bisect_left(words, prefix)
            if i < len(words) and words[i].startswith(prefix):
                return kw
        for required, pattern in self.phrases:
            if required <= text.words:
                m = pattern.search(text.text)
                if m:
                    return m.group(0)
        return None
