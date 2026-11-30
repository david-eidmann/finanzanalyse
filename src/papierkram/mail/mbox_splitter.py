"""Streams the messages of an mbox file from a byte offset, without loading the file.

A message starts at a 'From ' line. Accepted as separator:
  - Thunderbird's own form 'From - Tue Nov 26 10:00:00 2026' anywhere at a line start, or
  - any 'From <x> ... hh:mm ... yyyy' line that follows an empty line (classic mbox).
'From ' inside a body is normally escaped as '>From ' (never a separator); an unescaped one is
only taken as separator if it also looks like a date line after an empty line.

The file is read in chunks; only the current message is held in memory."""
from __future__ import annotations

import re
from pathlib import Path
from typing import BinaryIO, Iterator

from .mail_error import MailError
from .raw_message import RawMessage


class MboxSplitter:
    CHUNK = 8 * 1024 * 1024
    THUNDERBIRD_SEP = re.compile(rb"From - \w{3} \w{3} [ \d]\d \d\d:\d\d:\d\d \d{4}\r?$")
    CLASSIC_SEP = re.compile(rb"From \S*[^\r\n]* \d{1,2}:\d\d(:\d\d)?[^\r\n]* \d{4}[^\r\n]*$")

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def messages(self, start: int = 0) -> Iterator[RawMessage]:
        """the messages from byte offset start (which must be a message start) to the end of file"""
        with open(self.path, "rb") as f:
            yield from self._scan(f, start)

    def _scan(self, f: BinaryIO, start: int) -> Iterator[RawMessage]:
        f.seek(start)
        buf = f.read(self.CHUNK)
        if not buf:
            return
        if not buf.startswith(b"From "):
            raise MailError(f"{self.path} @ {start}: hier beginnt keine Nachricht ('From '-Zeile fehlt)")
        base = start           # file offset of buf[0]
        msg_start = 0          # index in buf of the current message's separator
        search = 1
        eof = False
        while True:
            i = buf.find(b"\nFrom ", search)
            if i < 0:
                if eof:
                    break
                more = f.read(self.CHUNK)
                if not more:
                    eof = True
                    continue
                search = max(len(buf) - msg_start - 6, 1)
                buf = buf[msg_start:] + more
                base += msg_start
                msg_start = 0
                continue
            line_start = i + 1
            line_end = buf.find(b"\n", line_start)
            if line_end < 0 and not eof:
                more = f.read(self.CHUNK)
                if more:
                    search = i - msg_start
                    buf = buf[msg_start:] + more
                    base += msg_start
                    msg_start = 0
                    continue
                eof = True
            line = buf[line_start: line_end if line_end >= 0 else len(buf)]
            if self._is_separator(buf, i, line):
                yield RawMessage(base + msg_start, buf[msg_start:line_start])
                msg_start = line_start
            search = line_start
        yield RawMessage(base + msg_start, buf[msg_start:])

    def _is_separator(self, buf: bytes, newline: int, line: bytes) -> bool:
        if self.THUNDERBIRD_SEP.match(line):
            return True
        after_blank = buf[newline - 1: newline] == b"\n" or buf[max(newline - 2, 0): newline] == b"\n\r"
        return after_blank and self.CLASSIC_SEP.match(line) is not None
