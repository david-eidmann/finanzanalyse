"""A cursor over the lines of a conversation file (ConversationFile.parse); number = the 1-based number
of the line read last. Every failure is an UnreadableDocumentError naming the line."""
from __future__ import annotations

from ..transcription.errors import UnreadableDocumentError


class ConversationFileLines:
    """a cursor over the lines of a conversation file; number = 1-based number of the line read last"""

    def __init__(self, lines: list[str]):
        self._lines = lines
        self.number = 0

    @property
    def done(self) -> bool:
        return self.number >= len(self._lines)

    @property
    def left(self) -> int:
        return len(self._lines) - self.number

    def peek(self) -> str | None:
        return None if self.done else self._lines[self.number]

    def next(self, where: str = "") -> str:
        if self.done:
            raise UnreadableDocumentError(f"endet vorzeitig{f' in {where}' if where else ''} - die Datei ist "
                                          f"unvollständig")
        self.number += 1
        return self._lines[self.number - 1]

    def take(self, count: int) -> list[str]:
        taken = self._lines[self.number:self.number + count]
        self.number += count
        return taken

    def value(self, key: str, where: str = "") -> str:
        line = self.next(where)
        if line == f"{key}:":
            return ""
        if not line.startswith(f"{key}: "):
            raise UnreadableDocumentError(f"Zeile {self.number}{f' ({where})' if where else ''}: '{key}:' erwartet, "
                                          f"steht dort aber nicht")
        return line[len(key) + 2:]

    def values(self, key: str) -> list[str]:
        """the values of the lines key: that follow (none, one or more)"""
        found = []
        while (line := self.peek()) is not None and (line == f"{key}:" or line.startswith(f"{key}: ")):
            found.append(self.value(key))
        return found
