"""The stored original of a mail conversation (.mailtext): every mail complete and unstripped, in the
order given (the caller passes them in date order).

Format 1 - UTF-8 without BOM, LF, ends with a line end:

    Mail-Schriftwechsel, Format 1
    Mails: <M>
    then per mail: an empty line and the block
    Message-ID: <id>
    Datum: <ISO date and time as datetime.isoformat() writes it> | unbekannt
    Von: <sender>
    An: <recipient>                                  (one line per recipient, none without)
    Betreff: <subject>
    Richtung: gesendet | empfangen
    Anhang: <name> (<media type> | unbekannt, <N> Bytes)   (one line per attachment, none without)
    Zeilen: <N>
    an empty line, then exactly N body lines verbatim (ConversationMail.body_lines)

The line count makes the body unambiguous without any escaping: a body line that looks like a header
line is read as a body line. A header value never holds a line break (ConversationMail folds it). Nothing
from the run, the machine or the mail index is in it: the same mails render the same bytes.

parse is strict: anything that is not exactly this format raises UnreadableDocumentError with the reason
(German, without the file name - the reader puts it in front); as a last check the parsed mails must
render to the very same bytes, so a file that was changed by hand in any detail is refused, never guessed."""
from __future__ import annotations

import re
from datetime import datetime

from ..transcription.errors import UnreadableDocumentError
from .conversation_attachment import ConversationAttachment
from .conversation_file_lines import ConversationFileLines
from .conversation_mail import ConversationMail


class ConversationFile:
    FIRST_LINE = "Mail-Schriftwechsel, Format 1"
    UNKNOWN = "unbekannt"
    SENT, RECEIVED = "gesendet", "empfangen"
    ATTACHMENT = re.compile(r"(.*) \(([^\s(),]+), (\d+) Bytes\)")
    COUNT = re.compile(r"0|[1-9]\d{0,8}")

    # --- writing ---------------------------------------------------------------------------------------
    @classmethod
    def render(cls, mails) -> bytes:
        mails = tuple(mails)
        if not mails:
            raise ValueError("a conversation file needs at least one mail")
        lines = [cls.FIRST_LINE, f"Mails: {len(mails)}"]
        for mail in mails:
            lines.append("")
            lines.extend(cls._head(mail))
            body = mail.body_lines
            lines += [f"Zeilen: {len(body)}", ""] + body
        return ("\n".join(lines) + "\n").encode("utf-8")

    @classmethod
    def _head(cls, mail: ConversationMail) -> list[str]:
        lines = [cls._line("Message-ID", mail.message_id),
                 cls._line("Datum", mail.date.isoformat() if mail.date else cls.UNKNOWN),
                 cls._line("Von", mail.sender)]
        lines += [cls._line("An", recipient) for recipient in mail.recipients]
        lines += [cls._line("Betreff", mail.subject), cls._line("Richtung", cls.SENT if mail.own else cls.RECEIVED)]
        lines += [cls._line("Anhang", f"{a.name} ({a.content_type or cls.UNKNOWN}, {a.size} Bytes)")
                  for a in mail.attachments]
        return lines

    @staticmethod
    def _line(key: str, value: str) -> str:
        return f"{key}: {value}" if value else f"{key}:"

    # --- reading ---------------------------------------------------------------------------------------
    @classmethod
    def parse(cls, data: bytes) -> tuple[ConversationMail, ...]:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise UnreadableDocumentError(f"kein UTF-8 (Byte {e.start}) - kein Mail-Schriftwechsel dieses "
                                          f"Programms") from None
        lines = text.split("\n")
        if lines[0] != cls.FIRST_LINE:
            raise UnreadableDocumentError(f"die erste Zeile ist nicht '{cls.FIRST_LINE}' - kein Mail-Schriftwechsel "
                                          f"dieses Programms")
        if lines[-1] != "":
            raise UnreadableDocumentError("endet nicht mit einem Zeilenende - die Datei ist unvollständig")
        reader = ConversationFileLines(lines[:-1])
        reader.next()
        total = cls._count(reader, "Mails")
        if total == 0:
            raise UnreadableDocumentError("enthält keine Mail (Mails: 0)")
        mails = tuple(cls._mail(reader, number, total) for number in range(1, total + 1))
        if not reader.done:
            raise UnreadableDocumentError(f"Zeile {reader.number + 1}: nach der letzten von {total} Mails steht "
                                          f"noch Text")
        if cls.render(mails) != data:
            raise UnreadableDocumentError(f"Zeile {cls._first_difference(cls.render(mails), data)}: nicht in der "
                                          f"festen Form des Formats - von Hand geändert?")
        return mails

    @classmethod
    def _mail(cls, reader: ConversationFileLines, number: int, total: int) -> ConversationMail:
        where = f"Mail {number} von {total}"
        if reader.next(where) != "":
            raise UnreadableDocumentError(f"Zeile {reader.number}: vor {where} fehlt die Leerzeile")
        message_id = reader.value("Message-ID", where)
        date = cls._date(reader.value("Datum", where), reader, where)
        sender = reader.value("Von", where)
        recipients = reader.values("An")
        subject = reader.value("Betreff", where)
        direction = reader.value("Richtung", where)
        if direction not in (cls.SENT, cls.RECEIVED):
            raise UnreadableDocumentError(f"Zeile {reader.number} ({where}): Richtung '{direction}' ist weder "
                                          f"'{cls.SENT}' noch '{cls.RECEIVED}'")
        attachments = tuple(cls._attachment(value, reader, where) for value in reader.values("Anhang"))
        count = cls._count(reader, "Zeilen", where)
        if reader.next(where) != "":
            raise UnreadableDocumentError(f"Zeile {reader.number} ({where}): nach 'Zeilen:' fehlt die Leerzeile")
        if reader.left < count:
            raise UnreadableDocumentError(f"{where}: {count} Zeilen angekündigt, nur {reader.left} vorhanden - "
                                          f"die Datei ist unvollständig")
        body = "\n".join(reader.take(count))
        return ConversationMail(message_id, date, sender, recipients, subject, direction == cls.SENT, attachments,
                                body)

    @classmethod
    def _count(cls, reader: ConversationFileLines, key: str, where: str = "") -> int:
        value = reader.value(key, where)
        if not cls.COUNT.fullmatch(value):
            raise UnreadableDocumentError(f"Zeile {reader.number}{f' ({where})' if where else ''}: '{key}: {value}' "
                                          f"ist keine Anzahl")
        return int(value)

    @classmethod
    def _date(cls, value: str, reader: ConversationFileLines, where: str) -> datetime | None:
        if value == cls.UNKNOWN:
            return None
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            raise UnreadableDocumentError(f"Zeile {reader.number} ({where}): Datum '{value}' ist kein Datum "
                                          f"und nicht '{cls.UNKNOWN}'") from None

    @classmethod
    def _attachment(cls, value: str, reader: ConversationFileLines, where: str) -> ConversationAttachment:
        m = cls.ATTACHMENT.fullmatch(value)
        if not m:
            raise UnreadableDocumentError(f"{where}: Anhang '{value}' hat nicht die Form 'Name (Typ, N Bytes)'")
        content_type = "" if m[2] == cls.UNKNOWN else m[2]
        return ConversationAttachment(m[1], content_type, int(m[3]))

    @staticmethod
    def _first_difference(expected: bytes, data: bytes) -> int:
        for number, (a, b) in enumerate(zip(expected.split(b"\n"), data.split(b"\n")), 1):
            if a != b:
                return number
        return min(expected.count(b"\n"), data.count(b"\n")) + 1
