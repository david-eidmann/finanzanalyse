"""The sensitive strings found WITHOUT a list - by their shape. Dates, amounts, percentages and years stay
readable (the model needs them for deadlines and amounts); everything identifier-like is masked, which loses
nothing because the answer is mapped back (the sidecar still says 'Rechnung Nr. 2026-0042').

Kinds (Placeholder):
- MAIL   the local part of every mail address ('[MAIL-1]@generali.de'): the domain stays readable (it tells
         the model who the counterpart is); a listed term in the domain (an own domain) is masked as a term;
- IBAN   'DE89 3704 0044 0532 0130 00' with or without spaces (country code, check digits, groups of 4);
- BIC    an 8/11-character BIC only next to an IBAN (300 characters) or after 'BIC'/'SWIFT' - alone the
         shape is an ordinary upper-case word;
- TEL    a number with '+'/'00' and country code, a 0-prefixed number with a separator ('06151 123456',
         '0170/1234567'), or any number after Tel./Telefon/Fax/Mobil/Handy;
- STEUER a tax number '013/815/08153' and a tax id grouped '12 345 678 901';
- SVNR   a social-security number '12 150485 M 123'; KVNR a health-insurance number 'A123456789';
- GEBURT a date after 'geb.', 'geboren (am)', 'Geburtsdatum', 'Geburtstag' (any other date stays);
- KFZ    a German number plate 'DA-X 1818', 'F AB 123';
- NUMMER long identifiers: a token with at least 6 digits, or letters with at least 4 digits and 7
         characters ('VS-2026-004711', 'KD12345678'), digit groups separated by single spaces with at least
         8 digits ('123 456 789 01'), and the value after a label such as Kundennummer, Vertragsnr.,
         Aktenzeichen, Kassenzeichen (at least 3 digits). Never a date (2026-12-02, 02.12.2026, 12/2026), an
         amount (1.234,56; 1234.5; 20.000), a percentage, a year or a year range (2025/2026);
- TEXT   a literal placeholder already in the text (it comes back unchanged).
A find inside another find is dropped by PseudonymSession (the longer one wins)."""
from __future__ import annotations

import re

from .placeholder import Placeholder
from .sensitive_span import SensitiveSpan

PATTERN_RANK = 100          # listed terms (rank < 100) win an overlap of the same length


class SensitivePatterns:
    MAIL = re.compile(r"(?<![\w.%+\-])([A-Za-z0-9][A-Za-z0-9._%+\-]*)@(?=[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,})")
    IBAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?(?![A-Za-z0-9])")
    BIC = re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}(?:[A-Z0-9]{3})?(?![A-Za-z0-9])")
    BIC_LABEL = re.compile(r"(?i:\b(?:bic|swift)(?:[-\s]?code)?)\W{0,5}$")
    PHONE_INTL = re.compile(r"(?<![\w+])(?:\+|00)[1-9]\d{0,2}[\s\-/]*(?:\(0\)[\s\-/]*)?\d(?:[\s\-/]?\d){5,13}(?![\w])")
    PHONE_NATIONAL = re.compile(r"(?<![\w.,/])0[1-9]\d{1,4}(?:\s?[/\-]\s?|\s)\d(?:[\s\-]?\d){3,10}(?![\w])(?![.,]\d)")
    PHONE_LABELLED = re.compile(r"(?i:\b(?:tel(?:efon)?|fax|mobil(?:funk)?|handy|fon|phone)\b)\.?\s*(?:\w{0,8}\.?\s*)?:?\s*"
                                r"([+(]?\d[\d\s()/\-]{4,}\d)")
    TAX_NUMBER = re.compile(r"(?<![\d/])\d{2,3}/\d{3,4}/\d{4,5}(?![\d/])")
    TAX_ID = re.compile(r"(?<![\d.,])\d{2} \d{3} \d{3} \d{3}(?!\d|[.,]\d)")
    SOCIAL = re.compile(r"(?<![A-Za-z0-9])\d{2} ?\d{6} ?[A-Z] ?\d{3}(?![A-Za-z0-9])")
    HEALTH = re.compile(r"(?<![A-Za-z0-9])[A-Z]\d{9}(?![A-Za-z0-9])")
    BIRTH = re.compile(r"(?i:\b(?:geb\.|(?:geboren(?:\s+am)?|geburtsdatum|geburtstag)\b))\s*:?\s*"
                       r"(\d{1,2}\.\s?\d{1,2}\.\s?\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\.\s?[A-Za-zÄÖÜäöü]+\.?\s\d{4})")
    PLATE = re.compile(r"(?<![\w\-])[A-ZÄÖÜ]{1,3}[ \-][A-Z]{1,2} ?\d{1,4}[EH]?(?![\w\-])")
    TOKEN = re.compile(r"(?<![\w\-/.])(?=[\w\-/.]*\d)[A-Za-z0-9](?:[A-Za-z0-9]|[\-/.](?=[A-Za-z0-9]))*")
    GROUPS = re.compile(r"(?<![\d,.\-/])\d{2,5}(?: \d{2,5}){2,}(?!\d|[,.\-/]\d)")
    LABELLED = re.compile(
        r"(?i:\b(?:(?:kunden|vertrags|versicherungs|versicherten|policen|mitglieds|personal|rechnungs|auftrags|"
        r"buchungs|kassen|mandats|steuer|zahlungs|bestell|schadens?|vorgangs|konto|antrags|sachstands|"
        r"teilnehmer|zähler|zaehler|beitrags|depot)[\-]?(?:nummer|nr\.?|kennung|zeichen|referenz)|aktenzeichen|"
        r"az\.|vsnr|vers\.-?nr\.?|referenz|kassenzeichen|kd\.?-?nr\.?|mandatsreferenz|gläubiger-id|"
        r"glaeubiger-id))\s*:?\s*([A-Za-z0-9][A-Za-z0-9\-/.]*)")
    DATE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\.\d{1,2}\.(?:\d{2}|\d{4})|\d{1,2}/\d{4}|\d{4}/\d{1,2}"
                      r"|\d{1,2}/\d{1,2}/\d{2,4}|(?:19|20)\d\d[/\-](?:19|20)?\d\d|\d{1,2}:\d{2}(?::\d{2})?"
                      r"|\d{1,2}\.\d{1,2}\.?|(?:19|20)\d{2}(?:-\d{1,2})?")
    AMOUNT = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+[.,]\d{1,2}|\d+,\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?")

    def find(self, text: str) -> list[SensitiveSpan]:
        spans: list[SensitiveSpan] = []

        def add(start: int, end: int, kind: str, rank: int = PATTERN_RANK) -> None:
            if end > start:
                spans.append(SensitiveSpan(start, end, kind, rank))

        for m in Placeholder.LITERAL.finditer(text):
            add(m.start(), m.end(), Placeholder.TEXT, 0)
        for m in self.MAIL.finditer(text):
            add(m.start(1), m.end(1), Placeholder.MAIL)
        ibans = [(m.start(), m.end()) for m in self.IBAN.finditer(text) if sum(c.isdigit() for c in m.group()) >= 8]
        for start, end in ibans:
            add(start, end, Placeholder.IBAN)
        for m in self.BIC.finditer(text):
            near = any(abs(m.start() - e) <= 300 or abs(s - m.end()) <= 300 for s, e in ibans)
            if near or self.BIC_LABEL.search(text[max(0, m.start() - 20):m.start()]):
                add(m.start(), m.end(), Placeholder.BIC)
        for regex in (self.PHONE_INTL, self.PHONE_NATIONAL):
            for m in regex.finditer(text):
                add(m.start(), m.end(), Placeholder.PHONE)
        for m in self.PHONE_LABELLED.finditer(text):
            value = m.group(1).rstrip()
            if sum(c.isdigit() for c in value) >= 5 and not self._date_or_amount(value):
                add(m.start(1), m.start(1) + len(value), Placeholder.PHONE)
        for regex in (self.TAX_NUMBER, self.TAX_ID):
            for m in regex.finditer(text):
                add(m.start(), m.end(), Placeholder.TAX)
        for m in self.SOCIAL.finditer(text):
            add(m.start(), m.end(), Placeholder.SOCIAL)
        for m in self.HEALTH.finditer(text):
            add(m.start(), m.end(), Placeholder.HEALTH)
        for m in self.BIRTH.finditer(text):
            add(m.start(1), m.end(1), Placeholder.BIRTH)
        for m in self.PLATE.finditer(text):
            add(m.start(), m.end(), Placeholder.PLATE)
        for m in self.TOKEN.finditer(text):
            if self._identifier(m.group()):
                add(m.start(), m.end(), Placeholder.NUMBER)
        for m in self.GROUPS.finditer(text):
            if self._digit_groups(m.group()):
                add(m.start(), m.end(), Placeholder.NUMBER)
        for m in self.LABELLED.finditer(text):
            value = m.group(1).rstrip(".-/")
            if sum(c.isdigit() for c in value) >= 3 and not self._date_or_amount(value):
                add(m.start(1), m.start(1) + len(value), Placeholder.NUMBER)
        return spans

    @classmethod
    def _identifier(cls, token: str) -> bool:
        digits = sum(c.isdigit() for c in token)
        letters = sum(c.isalpha() for c in token)
        if cls._date_or_amount(token):
            return False
        if letters == 0:
            return digits >= 6
        return digits >= 4 and len(token) >= 7

    @classmethod
    def _date_or_amount(cls, value: str) -> bool:
        value = value.strip()
        return bool(cls.DATE.fullmatch(value) or cls.AMOUNT.fullmatch(value))

    @staticmethod
    def _digit_groups(value: str) -> bool:
        groups = value.split(" ")
        if sum(len(g) for g in groups) < 8:
            return False
        return not all(len(g) == 4 and g[:2] in ("19", "20") for g in groups)     # years, not a number
