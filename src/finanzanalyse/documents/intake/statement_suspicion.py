"""Does a file look like a bank statement, depot statement or bank export of a bank the banking module
does not know? reason() names why, or returns None. Fail closed: an error while checking is a reason too.

1. The file name (and for a mail attachment the attachment name; NFC, casefold, umlauts as ae/oe/ue/ss,
   spaces, '_', '-' and '.' removed) contains a word of NAMES ('kontoauszug', 'umsaetze',
   'depotauszug', 'finanzstatus', 'kreditkartenabrechnung', ...). This catches a scan without text layer.
2. The local text - all pages together, not only the first (a statement behind a cover page) - holds
   all three (casefold, whitespace runs folded to one space):
   a. a title word of TITLES ('kontoauszug', 'umsatzübersicht', 'depotauszug', 'finanzstatus',
      'rechnungsabschluss', 'kreditkartenabrechnung', 'account statement', ...);
   b. an account: an IBAN or a word of ACCOUNTS ('konto-nr', 'kontonummer', 'depotnummer',
      'kartennummer', 'darlehensnummer', ...);
   c. a balance word of BALANCES ('kontostand', 'saldo', 'kurswert', 'restschuld', 'balance', ...).
An invoice that prints the sender's IBAN in its footer, or a bank letter that only mentions one of the
words, passes."""
from __future__ import annotations

import logging
import re
import unicodedata

log = logging.getLogger("finanzanalyse.documents.intake")


class StatementSuspicion:
    TITLES = ("kontoauszug", "kontoauszüge", "kontoabschluss", "rechnungsabschluss", "umsatzübersicht",
              "umsatzliste", "umsatzanzeige", "kontoumsätze", "kontoübersicht", "finanzstatus", "finanzreport",
              "depotauszug", "depotübersicht", "depotaufstellung", "kreditkartenabrechnung",
              "kreditkartenumsätze", "account statement", "bank statement",
              "statement of account")
    ACCOUNTS = ("konto-nr", "konto nr", "kontonummer", "kto-nr", "kto.-nr", "kto. nr", "depotnummer",
                "depot-nr", "depot nr", "kartennummer", "darlehensnummer", "darlehenskonto",
                "account number", "account no")
    BALANCES = ("kontostand", "saldo", "anfangssaldo", "endsaldo", "kurswert", "depotwert", "depotbestand",
                "restschuld", "balance")
    NAMES = ("kontoauszug", "kontoauszuege", "kontoabschluss", "rechnungsabschluss", "umsatzuebersicht",
             "umsatzliste", "umsatzanzeige", "umsaetze", "kontouebersicht", "finanzstatus", "finanzreport",
             "depotauszug", "depotuebersicht", "depotaufstellung", "kreditkartenabrechnung",
             "accountstatement", "bankstatement", "statementofaccount")
    IBAN = re.compile(r"\b[a-z]{2}\d{2}(?: ?[a-z0-9]{4}){3,7}(?: ?[a-z0-9]{1,3})?\b")
    _WHITESPACE = re.compile(r"\s+")
    _NAME_SEPARATORS = re.compile(r"[\s_.\-]+")
    _UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

    @classmethod
    def reason(cls, local_text: str | None, names: tuple[str, ...] = ()) -> str | None:
        """why the file looks like a statement (German, for the refusal), or None"""
        try:
            for name in names:
                word = cls._name_word(name)
                if word is not None:
                    return f"Dateiname '{name}' enthält '{word}'"
            title = cls._text_title(local_text)
            if title is not None:
                return f"Textebene: '{title}' mit Konto und Kontostand/Saldo"
            return None
        except Exception as e:      # noqa: BLE001 - fail closed: what cannot be checked is not sent
            log.warning("statement suspicion check failed", exc_info=e)
            return f"nicht prüfbar ({type(e).__name__}: {e})"

    @classmethod
    def _name_word(cls, name: str) -> str | None:
        if not name:
            return None
        folded = unicodedata.normalize("NFC", name).casefold().translate(cls._UMLAUTS)
        folded = cls._NAME_SEPARATORS.sub("", folded)
        return next((w for w in cls.NAMES if w in folded), None)

    @classmethod
    def _text_title(cls, local_text: str | None) -> str | None:
        """the title word of a text that holds a title, an account and a balance (all pages)"""
        if not local_text:
            return None
        text = cls._WHITESPACE.sub(" ", unicodedata.normalize("NFC", local_text).casefold())
        title = next((t for t in cls.TITLES if t in text), None)
        if title is None:
            return None
        if not (any(a in text for a in cls.ACCOUNTS) or cls.IBAN.search(text)):
            return None
        return title if any(b in text for b in cls.BALANCES) else None
