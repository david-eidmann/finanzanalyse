"""The reading text of a mail conversation (what MailConversationReader returns): Markdown, the mails in
the order given (the file holds them in date order), text repeated from earlier mails left out
(RepeatedTextStripper).

Per mail one block:

    ## Mail 2 von 4 - 03.11.2025 14:02          ('Datum unbekannt' without a date)
    Von: <sender>
    An: <recipients, joined by ', '>             (only with recipients)
    Betreff: <subject>                           ('(ohne Betreff)' when empty)
    Anhänge: <names, joined by ', '>             (only with attachments)
    Von Gunnar gesendet.                         (only for his own mails: OWN_LINE)

    <body: every line verbatim, trailing blanks removed; leading and trailing empty lines dropped>
    [… N Zeilen ausgelassen: stehen wörtlich schon weiter oben in diesem Schriftwechsel]

'(kein Text)' stands for a body without any text (and nothing left out). A body line is never read as
structure: a line whose first non-blank characters are '#', '+++' or '\\', or that consists only of '-'
or '=' (a Markdown heading underline), gets one backslash in front of them; a line starting '<!--' (also
'<\\!--', '<\\\\!--' ...) gets one behind the '<'. escaped / unescaped are the exact pair, the Markdown
view shows the line unchanged. So no body line becomes a heading, a sheet, slide or page marker or a
sidecar delimiter. Not covered: a page-marker-like '<!-- Seite N -->' in the MIDDLE of a body line (as in
every other local reader).

ExtractedText: text cut at LocalTextLimits.MAX_TEXT_CHARS (TextCut, its note); parts None (the field
means sheets or slides); notes: when text was left out, one sentence how much and that the original has
every mail complete; newest_last True (the header call sees the END of a long conversation: HeaderPrompt)."""
from __future__ import annotations

import dataclasses
import re

from ..localtext.extracted_text import ExtractedText
from ..localtext.extracted_text_builder import ExtractedTextBuilder
from .conversation_mail import ConversationMail
from .repeated_text_stripper import RepeatedTextStripper


class ConversationText:
    NAME = "Mail-Schriftwechsel"
    OWN_LINE = "Von Gunnar gesendet."
    EMPTY_BODY = "(kein Text)"
    ESCAPE = "\\"
    STRUCTURE = re.compile(r"(\s*)(?:(<)\\*!--|#|\+\+\+|\\|-+\s*$|=+\s*$)")
    ESCAPED = re.compile(r"(\s*)(?:(<)\\+!--|\\(?:#|\+\+\+|\\|-+\s*$|=+\s*$))")

    def __init__(self, mails):
        self.mails: tuple[ConversationMail, ...] = tuple(mails)
        if not self.mails:
            raise ValueError("a conversation text needs at least one mail")

    def extracted(self) -> ExtractedText:
        builder = ExtractedTextBuilder(self.NAME)
        stripper = RepeatedTextStripper()
        dropped_lines, dropped_mails = 0, 0
        for number, mail in enumerate(self.mails, 1):
            lines = mail.body_lines
            kept = stripper.cut(lines)
            stripper.add(mail.body)
            dropped = len(lines) - kept
            if dropped:
                dropped_lines += dropped
                dropped_mails += 1
            builder.text(self._block(mail, number, lines[:kept], dropped))
        if dropped_lines:
            builder.note(f"Wiederholter Text ausgelassen: {dropped_lines} Zeilen aus {dropped_mails} Mail(s) stehen "
                         f"wörtlich schon in früheren Mails dieses Schriftwechsels; das Original enthält jede Mail "
                         f"vollständig.")
        return dataclasses.replace(builder.build(), newest_last=True)

    def _block(self, mail: ConversationMail, number: int, body: list[str], dropped: int) -> str:
        when = mail.date.strftime("%d.%m.%Y %H:%M") if mail.date else "Datum unbekannt"
        lines = [f"## Mail {number} von {len(self.mails)} - {when}", f"Von: {mail.sender or '(unbekannt)'}"]
        if mail.recipients:
            lines.append("An: " + ", ".join(mail.recipients))
        lines.append(f"Betreff: {mail.subject or '(ohne Betreff)'}")
        if mail.attachments:
            lines.append("Anhänge: " + ", ".join(a.name or "(ohne Namen)" for a in mail.attachments))
        if mail.own:
            lines.append(self.OWN_LINE)
        text = [self.escaped(line.rstrip()) for line in body]
        while text and not text[-1]:
            text.pop()
        while text and not text[0]:
            text.pop(0)
        lines += [""] + (text or ([] if dropped else [self.EMPTY_BODY]))
        if dropped:
            lines.append(self.marker(dropped))
        return "\n".join(lines)

    @staticmethod
    def marker(lines: int) -> str:
        return f"[… {lines} Zeilen ausgelassen: stehen wörtlich schon weiter oben in diesem Schriftwechsel]"

    @classmethod
    def escaped(cls, line: str) -> str:
        m = cls.STRUCTURE.match(line)
        if not m:
            return line
        at = m.end(1) + (1 if m.group(2) else 0)      # '<!--': behind the '<', so the comment never opens
        return line[:at] + cls.ESCAPE + line[at:]

    @classmethod
    def unescaped(cls, line: str) -> str:
        m = cls.ESCAPED.match(line)
        if not m:
            return line
        at = m.end(1) + (1 if m.group(2) else 0)
        return line[:at] + line[at + 1:]
