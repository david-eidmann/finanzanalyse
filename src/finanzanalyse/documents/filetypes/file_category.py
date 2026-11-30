"""What the archive does with a file of a given type."""
from __future__ import annotations

import enum


class FileCategory(enum.Enum):
    TRANSCRIBED = "abschrift_api"       # the API reads the file itself and writes the transcript (PDF, image, .txt)
    LOCAL_TEXT = "abschrift_lokal"      # a local reader extracts the text; the API only fills the header
    ARCHIVE = "archiv"                  # a container: its members become sources of their own, it is not stored
    LEFT_OUT = "ausgelassen"            # no paperwork (code, programs, decoration ...): listed as left out on purpose
    UNSUPPORTED = "nicht_unterstuetzt"  # might be paperwork, but nothing here can read it: listed as failed, with a hint
