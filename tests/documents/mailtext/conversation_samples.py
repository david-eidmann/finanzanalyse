"""Invented mail conversations for the tests of the conversation file and its reading text: no real names,
addresses or amounts. mail(...) builds one ConversationMail with defaults; quoted(body) prefixes every
line with '> ' as a mail program does under a reply."""
from __future__ import annotations

from datetime import datetime

from finanzanalyse.documents.mailtext.conversation_attachment import ConversationAttachment
from finanzanalyse.documents.mailtext.conversation_mail import ConversationMail

SHOP = "Erika Beispiel <service@beispielwerke.example>"
GUNNAR = "Gunnar <gunnar@example.org>"

OFFER = """Sehr geehrter Herr Muster,

vielen Dank für Ihre Anfrage vom 28.10.2025. Wir bieten Ihnen den erfundenen Tarif Basis zu
12,34 Euro im Monat an. Die Mindestlaufzeit beträgt zwölf Monate, danach ist der Vertrag
monatlich kündbar. Die Grundgebühr entfällt im ersten Jahr.

Bitte bestätigen Sie das Angebot bis zum 15.11.2025, damit wir den Anschluss zum 01.12.2025
freischalten können.

Mit freundlichen Grüßen
Erika Beispiel
Kundenservice Beispielwerke GmbH
Musterstraße 1, 12345 Erfundenstadt
"""

QUESTION = """Hallo Frau Beispiel,

eine Frage vorab: gilt die entfallene Grundgebühr auch, wenn ich erst zum 01.01.2026 wechsle?

Viele Grüße
Gunnar
"""

ANSWER = """Sehr geehrter Herr Muster,

ja, die Grundgebühr entfällt auch bei einem Wechsel zum 01.01.2026. Das Angebot verlängern wir
dafür bis zum 15.12.2025. Alle anderen Bedingungen bleiben unverändert.

Mit freundlichen Grüßen
Erika Beispiel
Kundenservice Beispielwerke GmbH
Musterstraße 1, 12345 Erfundenstadt
"""


def mail(body: str, number: int = 1, own: bool = False, subject: str = "Angebot Tarif Basis",
         attachments=(), date: datetime | None = None) -> ConversationMail:
    return ConversationMail(f"m{number}@beispielwerke.example", date or datetime(2025, 11, number, 9, 30),
                            GUNNAR if own else SHOP, (SHOP,) if own else (GUNNAR,), subject, own,
                            tuple(attachments), body)


def quoted(body: str, depth: int = 1) -> str:
    return "\n".join(">" * depth + (" " + line if line else "") for line in body.rstrip("\n").split("\n"))


def rewrapped(body: str, width: int) -> str:
    """the body's paragraphs re-wrapped at another width and quoted - as a mail program does"""
    paragraphs = [" ".join(p.split()) for p in body.split("\n\n")]
    out = []
    for paragraph in paragraphs:
        line = ""
        for word in paragraph.split():
            if line and len(line) + 1 + len(word) > width:
                out.append("> " + line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        out += (["> " + line] if line else []) + [">"]
    return "\n".join(out)


def attachment(name: str = "Angebot.pdf") -> ConversationAttachment:
    return ConversationAttachment(name, "application/pdf", 4321)


def top_posted() -> list[ConversationMail]:
    """offer, question with the offer quoted, answer with both quoted (nested), thanks with all quoted"""
    two = QUESTION + "\nAm 03.11.2025 um 09:30 schrieb Erika Beispiel:\n" + quoted(OFFER)
    three = ANSWER + "\n-----Ursprüngliche Nachricht-----\n" + "\n".join("> " + line if line else ">"
                                                                         for line in two.split("\n"))
    four = ("Vielen Dank, dann wechsle ich zum 01.01.2026 und bestätige hiermit das Angebot.\n\nGunnar\n\n"
            "Am 05.11.2025 schrieb Erika Beispiel:\n" + quoted(three))
    return [mail(OFFER, 3, attachments=[attachment()]), mail(two, 4, own=True, subject="AW: Angebot Tarif Basis"),
            mail(three, 5, subject="AW: AW: Angebot Tarif Basis"), mail(four, 6, own=True, subject="AW: Angebot")]


def rewrapped_reply() -> list[ConversationMail]:
    return [mail(OFFER, 3), mail("Einverstanden, ich nehme das Angebot an.\n\nGunnar\n\n"
                                 "Erika Beispiel schrieb:\n" + rewrapped(OFFER, 52), 4, own=True)]


def outlook_reply() -> list[ConversationMail]:
    """an HTML mail program: attribution block, the quote without '>' and with other line breaks"""
    flat = "\n".join(" ".join(p.split()) for p in OFFER.split("\n\n"))
    body = ("Guten Tag,\n\nbitte schicken Sie mir den Vertrag zu.\n\nGunnar\n\n"
            "-----Ursprüngliche Nachricht-----\nVon: Erika Beispiel <service@beispielwerke.example>\n"
            "Gesendet: Montag, 3. November 2025 09:30\nAn: gunnar@example.org\nBetreff: Angebot Tarif Basis\n\n"
            + flat)
    return [mail(OFFER, 3), mail(body, 4, own=True)]


FORWARDED = """---------- Weitergeleitete Nachricht ---------
Von: Erfundene Hausverwaltung <info@hausverwaltung.example>
Datum: Fr., 31. Okt. 2025 um 11:00
Betreff: Nebenkostenabrechnung 2024

Sehr geehrte Mieter,

anbei die Nebenkostenabrechnung für 2024. Die Nachzahlung von 56,78 Euro ist bis zum 30.11.2025
fällig. Einwände sind innerhalb von zwölf Monaten nach Zugang schriftlich zu erheben.

Mit freundlichen Grüßen
Erfundene Hausverwaltung
"""


def forwarded() -> list[ConversationMail]:
    """a forward whose content is in no earlier mail of the document: everything stays"""
    return [mail(OFFER, 3), mail("Zur Info, bitte ablegen.\n\n" + FORWARDED, 4, own=True, subject="WG: Nebenkosten")]


def inline_answer() -> list[ConversationMail]:
    """answers between the quoted paragraphs: every answer stays"""
    paragraphs = OFFER.rstrip("\n").split("\n\n")
    answers = ["Danke für das Angebot.", "Gilt der Preis auch für einen Zweitanschluss im selben Haus?",
               "Bis wann genau brauchen Sie die Bestätigung schriftlich?", "Ok."]
    body = "\n\n".join(quoted(p) + "\n\n" + a for p, a in zip(paragraphs, answers))
    return [mail(OFFER, 3), mail(body, 4, own=True)]


def foreign_quote() -> list[ConversationMail]:
    """a reply quoting a mail that is not in the document (only this reply was selected)"""
    return [mail(ANSWER, 5), mail("Danke!\n\nAm 04.11.2025 schrieb Gunnar:\n" + quoted(QUESTION + "\n" + FORWARDED),
                                  6, own=False)]


def single() -> list[ConversationMail]:
    return [mail(OFFER + "\n" + quoted(QUESTION), 3)]


CONVERSATIONS = {"top_posted": top_posted, "rewrapped": rewrapped_reply, "outlook": outlook_reply,
                 "forwarded": forwarded, "inline": inline_answer, "foreign_quote": foreign_quote, "single": single}
