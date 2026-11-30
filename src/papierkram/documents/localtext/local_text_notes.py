"""The transcript body of a locally read document: the notes (ExtractedText.notes, and what the
header call adds) as a Markdown quote block in front of the text, so a reader of the sidecar sees
first what the transcript is not (cut, a sheet left out, the header made from a part).

body(notes, text): no notes -> text unchanged; else one line '> Hinweis: <note>' per note (line breaks
inside a note become blanks, so each stays one quote line), an empty line, then the text.
Used by every transcriber that stores such a text (ClaudeTranscriber, LocalTranscriber)."""
from __future__ import annotations


class LocalTextNotes:
    PREFIX = "> Hinweis: "

    @classmethod
    def body(cls, notes: tuple[str, ...] | list[str], text: str) -> str:
        lines = [cls.PREFIX + " ".join(note.split()) for note in notes if note.strip()]
        if not lines:
            return text
        return "\n".join(lines) + "\n\n" + text
