"""Calendar files (ics): every event (VEVENT) and task (VTODO) as a block.

Rules: lines are unfolded (a line that starts with a space or tab continues the previous one); a property
is 'NAME;PARAM=..:VALUE' (quote-aware); only properties directly in an event or task count (not those
of an alarm inside it). Per entry '## Termin: <SUMMARY>', then Beginn / Ende (DTSTART, DTEND or DUE:
a day -> ISO date, a time -> 'YYYY-MM-DD HH:MM' with ' UTC' or ' (<TZID>)'), Ort, Organisator,
Teilnehmer, Status (the calendar METHOD REQUEST/CANCEL/REPLY as Einladung/Absage/Antwort, then STATUS),
Wiederholung (RRULE as written), Beschreibung (escapes resolved). No event or task -> unreadable."""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .text_decoding import TextDecoding


class IcsReader(LocalTextReader):
    ENTRIES = ("VEVENT", "VTODO")
    METHODS = {"REQUEST": "Einladung", "CANCEL": "Absage", "REPLY": "Antwort"}
    DATE_TIME = re.compile(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})?(Z?)")
    DATE = re.compile(r"(\d{4})(\d{2})(\d{2})")
    ESCAPE = re.compile(r"\\([nN,;\\])")

    def read(self, path: Path) -> ExtractedText:
        method = ""
        entries: list[dict[str, list[tuple[dict[str, str], str]]]] = []
        stack: list[str] = []
        data = path.read_bytes()
        TextDecoding.require_text(data, path.name)
        for line in self._unfold(TextDecoding.decode(data)):
            name, params, value = self._property(line)
            if name == "BEGIN":
                stack.append(value.upper())
                if stack[-1] in self.ENTRIES and len(stack) == 2:
                    entries.append({})
            elif name == "END":
                if stack:
                    stack.pop()
            elif name == "METHOD" and len(stack) == 1:
                method = value.strip().upper()
            elif len(stack) == 2 and stack[-1] in self.ENTRIES and name:
                entries[-1].setdefault(name, []).append((params, value))
        if not entries:
            raise UnreadableDocumentError(f"{path.name}: enthält keinen Termin und keine Aufgabe")
        builder = ExtractedTextBuilder(path.name)
        for entry in entries:
            builder.text(self._entry(entry, method))
        return builder.build()

    def _unfold(self, text: str) -> list[str]:
        lines: list[str] = []
        for line in text.split("\n"):
            if line[:1] in (" ", "\t") and lines:
                lines[-1] += line[1:]
            elif line.strip():
                lines.append(line)
        return lines

    def _property(self, line: str) -> tuple[str, dict[str, str], str]:
        quoted, colon = False, -1
        for index, char in enumerate(line):
            if char == '"':
                quoted = not quoted
            elif char == ":" and not quoted:
                colon = index
                break
        if colon < 0:
            return "", {}, ""
        head, value = line[:colon], line[colon + 1:]
        fields, current, quoted = [], "", False
        for char in head:
            if char == '"':
                quoted = not quoted
            if char == ";" and not quoted:
                fields.append(current)
                current = ""
            else:
                current += char
        fields.append(current)
        params = {}
        for field in fields[1:]:
            key, _, val = field.partition("=")
            params[key.upper()] = val.strip('"')
        return fields[0].strip().upper(), params, value

    def _entry(self, entry: dict, method: str) -> str:
        def first(name: str) -> tuple[dict[str, str], str] | None:
            return entry[name][0] if name in entry else None

        def unescaped(value: str) -> str:
            return self.ESCAPE.sub(lambda m: "\n" if m.group(1) in "nN" else m.group(1), value).strip()

        summary = first("SUMMARY")
        lines = [f"## Termin: {unescaped(summary[1]) if summary and summary[1].strip() else '(ohne Titel)'}"]
        start = self._moment(*first("DTSTART")) if first("DTSTART") else ""
        if start:
            lines.append(f"Beginn: {start}")
        if (item := first("DTEND")):
            end = self._last_day(*item)
            if end != start:               # a one-day event shows no separate end
                lines.append(f"Ende: {end}")
        if (item := first("DUE")):
            lines.append(f"Ende: {self._moment(*item)}")
        if (item := first("LOCATION")) and item[1].strip():
            lines.append(f"Ort: {unescaped(item[1])}")
        if (item := first("ORGANIZER")):
            lines.append(f"Organisator: {self._person(*item)}")
        if "ATTENDEE" in entry:
            lines.append("Teilnehmer: " + "; ".join(self._person(*a) for a in entry["ATTENDEE"]))
        states = [s for s in (self.METHODS.get(method), (first("STATUS") or ({}, ""))[1].strip()) if s]
        if states:
            lines.append("Status: " + ", ".join(states))
        if (item := first("RRULE")):
            lines.append(f"Wiederholung: {item[1].strip()}")
        if (item := first("DESCRIPTION")) and item[1].strip():
            lines.append(f"Beschreibung: {unescaped(item[1])}")
        return "\n".join(lines)

    def _last_day(self, params: dict[str, str], value: str) -> str:
        """DTEND of a whole-day event is exclusive (RFC 5545): the last day is the day before"""
        if (m := self.DATE.fullmatch(value.strip())):
            try:
                return (date(int(m[1]), int(m[2]), int(m[3])) - timedelta(days=1)).isoformat()
            except ValueError:
                pass
        return self._moment(params, value)

    def _moment(self, params: dict[str, str], value: str) -> str:
        value = value.strip()
        if (m := self.DATE_TIME.fullmatch(value)):
            text = f"{m[1]}-{m[2]}-{m[3]} {m[4]}:{m[5]}"
            if m[7]:
                return text + " UTC"
            return text + (f" ({params['TZID']})" if params.get("TZID") else "")
        if (m := self.DATE.fullmatch(value)):
            return f"{m[1]}-{m[2]}-{m[3]}"
        return value

    def _person(self, params: dict[str, str], value: str) -> str:
        address = re.sub(r"^mailto:", "", value.strip(), flags=re.IGNORECASE)
        name = params.get("CN", "")
        return f"{name} <{address}>" if name and address else (name or address)
