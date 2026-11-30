"""A text split once into lowercase words, so many keyword lists can be tested cheaply."""
from __future__ import annotations

import re


class TokenizedText:
    WORD = re.compile(r"\w+")

    def __init__(self, text: str):
        self.text = text
        self.words = set(self.WORD.findall(text.lower()))
        self.sorted_words = sorted(self.words)
