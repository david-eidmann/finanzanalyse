"""Do the tables or the structured text of a locally read file look like account turnover or a bank
statement - also of a bank the banking module does not know, or a self-made table copied from one?
reason() names why (German, for the refusal) or returns None. Pure: nothing is read or written.

Cells are compared normalised: NFC, casefold, umlauts also as ae/oe/ue/ss, text in brackets removed
('BIC (SWIFT-Code)', 'Betrag (EUR)'), a cell split into parts at '/', '|', ',', ';', '+', '&', tab
('Soll/Haben', 'Sender / Empfänger', 'Kontonummer/IBAN'), every part without spaces and punctuation ('Gläubiger-ID'
-> 'glaeubigerid', 'Booking Date' -> 'bookingdate') and without a trailing currency ('Betrag in EUR',
'Umsatz €'). A part counts when it equals a word of a list exactly - 'Rechnungsbetrag' is no amount.

1. HEAD ROW: in the first LocalTextLimits.HEAD_ROWS rows of any table (ExtractedText.table_heads) one row
   names, each in its own or a shared cell,
   a. a BOOKING_DATES column with an AMOUNTS or an ACCOUNTS column ('Buchung | Betrag', 'Valuta | Soll/Haben');
   b. a DATE column with an AMOUNTS column AND an ACCOUNTS or TRANSACTION column - a date column is a word of
      DATES or any part ending in 'datum'/'date' ('Started Date', 'Rechnungsdatum'; not DATE_EXCEPTIONS);
      AMOUNTS also holds 'Wert', 'Brutto', 'Netto', 'Entgelt', 'Gebühr', 'Fee'; TRANSACTION names what only
      payment lists have: a counterparty ('Name', 'Händler'), a kind ('Typ', 'Art', 'Vorgang'), a state
      ('Status', 'State'), a currency ('Währung', 'Currency'), a transaction code
      (PayPal 'Datum | Beschreibung | Währung | Brutto ...', Revolut 'Type | Started Date | Amount | Currency
      ...', 'Datum | Typ | Wert | Notiz');
   c. a DATE column with a BALANCES column ('Datum | Text | Soll | Haben | Saldo', 'Date | Balance').
   Pass: 'Pos | Bezeichnung | Menge | Einzelpreis | Betrag', 'Datum | Leistung | Stunden | Betrag',
   'Datum | Beschreibung | Menge | Preis | Betrag', 'Datum | Rechnungsnr | Betrag', a Nebenkostenabrechnung
   ('Kostenart | Gesamtkosten | Verteilerschlüssel | Ihr Anteil') - a description or note column alone
   ('Beschreibung', 'Notiz', 'Text') does not count, or every dated invoice would be refused.
   Refused too eagerly, on purpose (--lokal still stores them): 'Datum | Empfänger/Konto/Verwendungszweck |
   Betrag' (donation list, own payment log, bookkeeping journals), a list of own invoices with a 'Status'
   or 'Name' column, a landlord's or insurer's account sheet with 'Saldo', household books with 'Buchung'.
2. ROWS (a table without a telling head): at least MIN_ROWS rows of one table each hold an IBAN-shaped
   cell (two letters, two digits, 11-30 letters/digits, spaces allowed, no checksum), a date cell and
   another cell that is an amount. One IBAN in an invoice is normal paperwork and passes.
3. TEXT (xml, html, text, and the first bytes of the file - see marker()): ISO 20022 account messages
   (ISO_20022: camt.05x/06x, pain.00x, BkToCstmr...), MT940/MT942 (at least MIN_SWIFT_TAGS different
   tags of SWIFT_TAGS at a line start), OFX/QIF (OFX_QIF). An e-invoice (UBL/XRechnung/ZUGFeRD) with
   its one payee IBAN in PayeeFinancialAccount has none of these and passes.
4. NAME: a file name (or the archive it came in) holds a word of NAMES ('umsatz' as in the Sparkasse
   export '...-umsatz.CSV', 'camt', 'mt940', 'ofx', 'qif') once the words of NAME_EXCEPTIONS
   ('umsatzsteuer') are removed - StatementSuspicion covers the statement words already.
"""
from __future__ import annotations

import re
import unicodedata

from ..localtext.extracted_text import ExtractedText
from ..localtext.local_text_limits import LocalTextLimits


class TableTurnoverCheck:
    BOOKING_DATES = ("buchungstag", "buchungsdatum", "buchung", "buchungstermin", "valuta", "valutadatum",
                     "valutatag", "wertstellung", "wertstellungstag", "wertstellungsdatum", "booking date",
                     "value date", "transaction date", "posting date", "date of booking")
    DATES = ("datum", "date", "tag", "zeitpunkt")         # and every part ending in 'datum' / 'date'
    DATE_SUFFIXES = ("datum", "date")
    DATE_EXCEPTIONS = ("update", "mandate", "candidate")
    BALANCES = ("saldo", "kontostand", "guthaben", "balance", "endsaldo", "neuer saldo", "running balance")
    AMOUNTS = BALANCES + ("betrag", "beträge", "umsatz", "umsätze", "umsatzbetrag", "buchungsbetrag", "soll",
                          "haben", "lastschrift", "gutschrift", "belastung", "eingang", "ausgang", "wert",
                          "brutto", "netto", "entgelt", "gebühr", "gebühren", "amount", "debit", "credit",
                          "fee", "fees", "gross", "net")
    ACCOUNTS = ("iban", "bic", "swift", "swift-code", "kontonummer", "konto", "konto-nr", "kto-nr",
                "kontonr", "auftragskonto", "gegenkonto", "empfängerkonto", "blz", "bankleitzahl",
                "verwendungszweck", "buchungstext", "buchungsinformation", "auftraggeber", "empfänger",
                "begünstigter", "zahlungspflichtiger", "zahlungsempfänger", "sender", "gläubiger-id",
                "gläubiger-identifikationsnummer", "mandatsreferenz", "mandatsref", "kundenreferenz",
                "end-to-end-referenz", "kontoinhaber", "kontoinhaberin", "account", "account number", "payee",
                "payer", "beneficiary", "counterparty", "remittance information", "bankkonto")
    TRANSACTION = ("name", "händler", "gegenpartei", "merchant", "typ", "type", "art", "vorgang",
                   "transaktionsart", "buchungsart", "status", "state", "währung", "whg", "currency",
                   "transaktionscode", "transaktions-id", "transaktionsnummer", "transaction id", "transaction code")
    ISO_20022 = ("camt.05", "camt.06", "pain.00", "bktocstmrstmt", "bktocstmracctrpt", "bktocstmrdbtcdtntfctn")
    SWIFT_TAGS = (":20:", ":25:", ":28c:", ":60f:", ":60m:", ":61:", ":62f:", ":62m:", ":86:")
    OFX_QIF = ("<ofx>", "ofxheader:", "<stmttrn>", "<banktranlist>", "!type:bank", "!type:ccard")
    NAMES = ("umsatz", "umsaetze", "camt", "mt940", "mt942", "ofx", "qif")
    NAME_EXCEPTIONS = ("umsatzsteuer",)
    MIN_ROWS = 3
    MIN_SWIFT_TAGS = 3

    _UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
    _BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
    _PARTS = re.compile(r"[/|,;+&\\\t]")
    _NOT_ALNUM = re.compile(r"[^0-9a-z€$]+")
    _CURRENCY = re.compile(r"(?:in)?(?:eur|euro|€|chf|usd|\$)$")
    IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
    DATE = re.compile(r"\b(?:\d{1,2}\.\d{1,2}\.(?:\d{4}|\d{2})?|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4})(?!\d)")
    AMOUNT = re.compile(r"[-+]?(?:\d{1,3}(?:[.' ]\d{3})+|\d+)(?:[.,]\d{1,2})?[-+]?|[-+]?[.,]\d{1,2}")
    _AMOUNT_NOISE = re.compile(r"(?:eur|euro|€|chf|usd|\$|\s)+", re.IGNORECASE)

    @staticmethod
    def word(text: str) -> str:
        """one normalised part (see the module text)"""
        folded = unicodedata.normalize("NFC", text).casefold().translate(TableTurnoverCheck._UMLAUTS)
        compact = TableTurnoverCheck._NOT_ALNUM.sub("", folded)
        stem = TableTurnoverCheck._CURRENCY.sub("", compact)
        return stem or compact

    @classmethod
    def _parts(cls, cell: str) -> set[str]:
        bare = cls._BRACKETS.sub(" ", unicodedata.normalize("NFC", str(cell)))
        parts = {cls.word(bare)} | {cls.word(p) for p in cls._PARTS.split(bare)}
        return {p for p in parts if p}

    @classmethod
    def _set(cls, words: tuple[str, ...]) -> frozenset[str]:
        return frozenset(cls.word(w) for w in words)

    # --- the rules -----------------------------------------------------------------------------------
    @classmethod
    def reason(cls, extracted: ExtractedText, names: tuple[str, ...] = ()) -> str | None:
        """why the file looks like account turnover or a statement (German), or None"""
        for name in names:
            found = cls.name_word(name)
            if found is not None:
                return f"Dateiname '{name}' enthält '{found}'"
        for table in extracted.table_heads:
            rows = table[:LocalTextLimits.HEAD_ROWS]
            head = cls._head_row(rows)
            if head is not None:
                return f"Tabellenkopf mit Buchungsspalten: {head}"
            if cls._turnover_rows(rows) >= cls.MIN_ROWS:
                return f"mindestens {cls.MIN_ROWS} Tabellenzeilen mit IBAN, Datum und Betrag"
        return cls.marker(extracted.text)

    @classmethod
    def name_word(cls, name: str) -> str | None:
        folded = re.sub(r"[\s_.\-]+", "", unicodedata.normalize("NFC", name).casefold().translate(cls._UMLAUTS))
        for exception in cls.NAME_EXCEPTIONS:
            folded = folded.replace(exception, "")
        return next((w for w in cls.NAMES if w in folded), None)

    @classmethod
    def marker(cls, text: str) -> str | None:
        """rule 3 on any text: the marker of an ISO 20022, MT940/942 or OFX/QIF account file, or None"""
        if not text:
            return None
        folded = text.casefold()
        found = next((m for m in cls.ISO_20022 + cls.OFX_QIF if m in folded), None)
        if found is not None:
            return f"Kontodaten-Format, Kennung '{found}'"
        tags = {t for t in cls.SWIFT_TAGS if re.search(r"(?m)^[ \t]*" + re.escape(t), folded)}
        if len(tags) >= cls.MIN_SWIFT_TAGS:
            return f"MT940-Kontoauszug, Felder {' '.join(sorted(tags))}"
        return None

    @classmethod
    def _head_row(cls, rows) -> str | None:
        groups = {kind: cls._set(words) for kind, words in (
            ("booking", cls.BOOKING_DATES), ("date", cls.DATES), ("amount", cls.AMOUNTS),
            ("balance", cls.BALANCES), ("account", cls.ACCOUNTS), ("transaction", cls.TRANSACTION))}
        for row in rows:
            cells = [(str(c), cls._parts(c)) for c in row if str(c).strip()]
            hit = {kind: next((c for c, parts in cells if parts & words), None) for kind, words in groups.items()}
            hit["date"] = hit["date"] or next((c for c, parts in cells if cls._dated(parts)), None)
            other = hit["account"] or hit["transaction"]
            for found in ((hit["booking"], hit["amount"] or hit["account"]),
                          (hit["date"], hit["amount"], other),
                          (hit["date"], hit["balance"])):
                if all(found):
                    return " | ".join(dict.fromkeys(found))
        return None

    @classmethod
    def _dated(cls, parts: set[str]) -> bool:
        return any(p.endswith(cls.DATE_SUFFIXES) and p not in cls.DATE_EXCEPTIONS for p in parts)

    @classmethod
    def _turnover_rows(cls, rows) -> int:
        return sum(1 for row in rows if cls._turnover_row([str(c).strip() for c in row]))

    @classmethod
    def _turnover_row(cls, cells: list[str]) -> bool:
        ibans = {i for i, c in enumerate(cells) if cls.IBAN.search(c.upper())}
        dates = {i for i, c in enumerate(cells) if i not in ibans and cls.DATE.search(c)}
        amounts = {i for i, c in enumerate(cells) if i not in ibans and i not in dates and c
                   and cls.AMOUNT.fullmatch(cls._AMOUNT_NOISE.sub("", c))}
        return bool(ibans and dates and amounts)
