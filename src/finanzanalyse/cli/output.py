"""The one place that writes user-facing text to the console (German, addressed to Gunnar).
Everything else uses logging."""
from __future__ import annotations

import sys
from typing import TextIO


class Output:
    def __init__(self, stream: TextIO | None = None, error_stream: TextIO | None = None):
        self.stream = stream or sys.stdout
        self.error_stream = error_stream or sys.stderr
        for s in (self.stream, self.error_stream):
            reconfigure = getattr(s, "reconfigure", None)
            if reconfigure is not None:
                # UTF-8 also when piped: Windows would use cp1252 there and Git Bash, files and
                # other tools show the umlauts garbled; a real console gets Unicode either way
                reconfigure(encoding="utf-8", errors="replace")

    def line(self, text: str = "") -> None:
        self.stream.write(text + "\n")
        self.stream.flush()

    def info(self, text: str) -> None:
        self.line(text)

    def warn(self, text: str) -> None:
        self.line(f"Achtung: {text}")

    def alert(self, text: str) -> None:
        """a warning that must not mix into the normal output (it may be piped): on stderr"""
        self.error_stream.write(f"Achtung: {text}\n")
        self.error_stream.flush()

    def error(self, text: str) -> None:
        self.error_stream.write(f"Fehler: {text}\n")
        self.error_stream.flush()

    def lines(self, lines, prefix: str = "  ") -> None:
        for text in lines:
            self.line(prefix + text)

    def report(self, report, ok_text: str, fail_text: str) -> int:
        """print a BackupReport-like object (lines, problems, ok); returns the exit code"""
        self.lines(report.lines)
        if report.ok:
            self.line(ok_text)
            return 0
        self.lines((f"PROBLEM: {p}" for p in report.problems))
        self.error(fail_text)
        return 1
