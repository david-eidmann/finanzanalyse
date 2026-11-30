"""Cuts a transcript to LocalTextLimits.MAX_TEXT_CHARS: at the last line end before the limit, with
the note that says how much is missing (the original is stored complete)."""
from __future__ import annotations

from .local_text_limits import LocalTextLimits


class TextCut:
    @classmethod
    def apply(cls, text: str) -> tuple[str, int, str | None]:
        """(text, total_chars, note or None)"""
        total = len(text)
        limit = LocalTextLimits.MAX_TEXT_CHARS
        if total <= limit:
            return text, total, None
        cut = text[:limit]
        end = cut.rfind("\n")
        if end > 0:
            cut = cut[:end]
        cut = cut.rstrip("\n") + "\n"
        note = (f"Abschrift gekürzt: die ersten {cls._grouped(len(cut))} von {cls._grouped(total)} Zeichen; "
                f"das Original ist vollständig abgelegt.")
        return cut, total, note

    @staticmethod
    def _grouped(number: int) -> str:
        return f"{number:,}".replace(",", ".")
