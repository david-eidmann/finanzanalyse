"""The stated limits of the local readers (one place).

MAX_FILE_BYTES: a larger file is not opened (DocumentTooLargeError).
MAX_PART_BYTES: no inner part of a container format (an XML part of a docx/xlsx/pptx/odf, pass.json,
  a stream of an old office file) is read beyond this many uncompressed bytes - read in a stream with a
  counter, never trusting the size the container claims (DocumentTooLargeError).
MAX_TEXT_CHARS: the transcript stored in the sidecar; a longer text is cut at a line end and the
  ExtractedText carries a note that says how much is missing (the original is stored complete).
HEAD_ROWS: rows per table handed to the bank rule (ExtractedText.table_heads).
MIN_HTML_CHARS: an html page with fewer visible non-space characters is decoration, not a paper
  (NotPaperworkError); a short page with real text (a booking confirmation) is a document."""
from __future__ import annotations


class LocalTextLimits:
    MAX_FILE_BYTES = 60_000_000
    MAX_PART_BYTES = 120_000_000
    MAX_TEXT_CHARS = 1_000_000
    HEAD_ROWS = 40
    MIN_HTML_CHARS = 40
