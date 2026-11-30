"""The question of one name classification call (NamePrompt): does a listed first name in a text mean a
member of Gunnar's family or someone else? Carries only what the call may see - never the document:

label: how the caller names the case in errors and logs (no content, e.g. 'Gespräch 3');
excerpts: the lines around each hit of a listed name (NameExcerpts: capped in length and number);
subject, parties: the subject and the display names of the parties;
first_names: the listed names that hit; family_name: the family name ('' when Gunnar gave none)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NameQuestion:
    label: str
    excerpts: tuple[str, ...]
    subject: str
    parties: tuple[str, ...]
    first_names: tuple[str, ...]
    family_name: str = ""
