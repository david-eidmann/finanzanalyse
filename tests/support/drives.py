"""A drive letter that is not connected - to simulate an unmounted cloud drive."""
import string
from pathlib import Path


def unused_drive() -> str | None:
    for letter in reversed(string.ascii_uppercase):
        if not Path(f"{letter}:\\").exists():
            return f"{letter}:\\"
    return None  # every letter in use: tests that need one skip
