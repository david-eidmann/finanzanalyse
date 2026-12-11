"""The one string after 'thunderbird.exe -compose': to, from, subject, plain text, the body file and the
attachments, each value in single quotes.

How Thunderbird reads it (GetArgs in MsgComposeCommands.js, read in the installed Thunderbird 161): a quote that
follows '=' opens a value, and the value ends only at a quote that is followed by ',' or by the end of the
string; commas inside are kept; a value in single quotes is taken raw (no URL decoding). Hence:
  - a comma in a value is safe (also proven by a real run with commas in the subject);
  - the sequence ', (quote, comma) would end the value early: refused;
  - control characters (U+0001 is GetArgs' own separator, line breaks) are refused;
  - the double quote is refused: Thunderbird hands the command line of a second start to the running instance,
    and how that path treats an escaped '"' is not proven;
  - attachments go as file: URIs (Path.as_uri: ',' and ''' are percent-encoded), which Thunderbird splits at
    ',file:' and resolves itself; several are joined with ','.
Every refusal is a DraftError naming the field and the character."""
from __future__ import annotations

import re
from pathlib import Path

from .draft_error import DraftError


class ComposeArgument:
    HTML = 1         # nsIMsgCompFormat.HTML: the message file is the HTML body
    PLAIN_TEXT = 2   # nsIMsgCompFormat.PlainText
    ADDRESS = re.compile(r"[^@\s,;<>'\"]+@[^@\s,;<>'\"]+\.[^@\s,;<>'\"]+")
    CONTROL = re.compile(r"[\x00-\x1f\x7f]")

    def __init__(self, to: list[str] | tuple[str, ...], sender: str, subject: str, message: Path,
                 attachments: list[Path] | tuple[Path, ...] = (), html: bool = False):
        if not to:
            raise DraftError("Kein Empfänger angegeben (--an)")
        for address in [*to, sender]:
            if not self.ADDRESS.fullmatch(address):
                raise DraftError(f"{address!r} ist keine einfache Mailadresse (name@domain, ohne Komma, Name "
                                 "oder Klammern)")
        if not subject.strip():
            raise DraftError("Der Betreff ist leer")
        if subject != subject.strip():
            raise DraftError("Der Betreff beginnt oder endet mit Leerraum - Thunderbird kürzt ihn im Fenstertitel")
        self.to = tuple(to)
        self.sender = sender
        self.subject = subject
        self.message = Path(message)
        self.attachments = tuple(Path(a) for a in attachments)
        self.html = html
        if not self.message.is_absolute():
            raise DraftError(f"Textdatei {self.message}: absoluter Pfad nötig")
        self._fields = [("to", ", ".join(self.to)), ("from", sender), ("subject", subject),
                        ("format", str(self.HTML if html else self.PLAIN_TEXT)), ("message", str(self.message))]
        if self.attachments:
            self._fields.append(("attachment", ",".join(self._uri(a) for a in self.attachments)))
        for name, value in self._fields:
            self.check(name, value)

    def text(self) -> str:
        return ",".join(f"{name}='{value}'" for name, value in self._fields)

    @classmethod
    def check(cls, name: str, value: str) -> None:
        if "'," in value:
            raise DraftError(f"{name}: die Zeichenfolge Hochkomma-Komma (',) zerlegt das Argument für Thunderbird "
                             f"- bitte umformulieren ({value[:60]!r})")
        if '"' in value:
            raise DraftError(f"{name}: das gerade Anführungszeichen (\") übergebe ich Thunderbird nicht (nicht "
                             f"erprobt) - bitte „…“ oder ' verwenden ({value[:60]!r})")
        bad = cls.CONTROL.search(value)
        if bad:
            raise DraftError(f"{name}: Steuerzeichen {ord(bad.group()):#04x} (etwa ein Zeilenumbruch) ist nicht "
                             f"erlaubt ({value[:60]!r})")

    @staticmethod
    def _uri(path: Path) -> str:
        if not path.is_absolute():
            raise DraftError(f"Anhang {path}: absoluter Pfad nötig")
        return path.as_uri()
