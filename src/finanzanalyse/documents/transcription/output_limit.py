"""Will the transcript of a file fit into one answer? Checked locally before a call is paid (review M2):
one API call returns at most max_tokens output tokens; a longer transcript ends with stop_reason
'max_tokens', is billed in full and thrown away.

Estimate of the output tokens: the larger of
- pages x TOKENS_PER_PAGE (the trial measured 1,420 to 1,568 output tokens per page; with a margin) and
- characters of the local text layer / CHARS_PER_TOKEN (dense pages, a .txt without pages),
plus RESERVE for the metadata of the answer and the thinking. Above max_tokens: DocumentTooLongError
("zu lang für einen Aufruf"), nothing is sent. Transcribing such a file in page ranges is a separate
step (not built); until then it can be stored with --lokal or split."""
from __future__ import annotations

import math

from .errors import DocumentTooLongError


class OutputLimit:
    TOKENS_PER_PAGE = 1600
    CHARS_PER_TOKEN = 3
    RESERVE = 4000
    LABEL = "zu lang für einen Aufruf"

    @classmethod
    def estimate(cls, pages: int | None, local_text: str | None) -> int:
        by_pages = max(1, pages or 0) * cls.TOKENS_PER_PAGE
        by_text = math.ceil(len(local_text or "") / cls.CHARS_PER_TOKEN)
        return max(by_pages, by_text) + cls.RESERVE

    @classmethod
    def check(cls, name: str, pages: int | None, local_text: str | None, max_tokens: int) -> None:
        needed = cls.estimate(pages, local_text)
        if needed > max_tokens:
            raise DocumentTooLongError(
                f"{name}: {cls.LABEL} - geschätzt {needed} Ausgabe-Tokens"
                + (f" für {pages} Seiten" if pages else "")
                + f", eine Antwort hat höchstens {max_tokens}; nichts gesendet (PDF teilen, mit --lokal ablegen "
                  "oder [dokumente] max_output_tokens erhöhen, höchstens 128000)")
