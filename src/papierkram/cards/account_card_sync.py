"""'karten konten-abgleich': an account card for every account of the database, created or brought up to date.
The database is only read, through the banking module (BankingRepository.accounts/ibans).

A card belongs to an account by db_konto (= account.storage_key), else by an IBAN both know. What the bank
files prove follows the database: iban (unless the card names an IBAN the database does not know yet - Gunnar's
newer knowledge after a merger stays, the database's IBANs become former ones), alte_iban (every other IBAN the
account had; entries Gunnar added stay), kontonummer, blz (from the German current IBAN), db_konto. bank_kurz,
bic, art and geschlossen_am are only filled when empty; a different value on the card stays and is reported (a card
that says 'sonst' for a clearing account - the mapping before 'verrechnung' existed - stays valid and gets a hint).
gueltig_ab is only filled when empty: the first booking date of the files naming the current IBAN; a value on the
card stays, silently - unless the IBAN changes now and the value is the first date of the former IBAN (what an
earlier run took from the database), then it moves on to the new IBAN's first date. Everything else (bank, bank_formular, inhaber, zweck, notiz, free fields) is never
touched. All cards are checked
together before the first is written."""
from __future__ import annotations

import re

from ..banking.account_lookup import AccountLookup
from ..banking.iban import Iban
from ..banking.repository import BankingRepository
from ..core.text_folding import TextFolding
from .account_sync_item import AccountSyncItem
from .card import Card
from .card_schema import CardSchema
from .card_store import CardStore
from .card_validator import CardValidator


class AccountCardSync:
    KINDS = {"giro": "giro", "savings": "sparen", "depot": "depot", "loan": "darlehen",
             "credit_card": "kreditkarte", "clearing": "verrechnung", "other": "sonst"}
    FILL_IF_EMPTY = ("bank_kurz", "bic", "art", "geschlossen_am")

    def __init__(self, store: CardStore, banking: BankingRepository):
        self.store = store
        self.banking = banking
        self.schema = CardSchema.of("konto")

    def run(self, dry_run: bool = False) -> list[AccountSyncItem]:
        cards = self.store.all()
        items = []
        for row in self.banking.accounts():
            item = self._item(row, cards)
            items.append(item)
            if item.status == AccountSyncItem.NEW:
                cards.append(item.card)
            elif item.status == AccountSyncItem.CHANGED:
                cards = [item.card if c.key == item.card.key else c for c in cards]
        CardStore.check_unique(cards)
        if not dry_run:
            for item in items:
                if item.status != AccountSyncItem.UNCHANGED:
                    self.store.save(item.card)
        return items

    def orphans(self) -> list[Card]:
        """account cards whose db_konto names no account of the database"""
        known = {row["storage_key"] for row in self.banking.accounts()}
        return [c for c in self.store.all() if c.kind == "konto" and c.get("db_konto") and c.get("db_konto") not in known]

    def _item(self, row, cards: list[Card]) -> AccountSyncItem:
        ibans = self.banking.ibans(row["id"])
        if row["iban"] and row["iban"] not in ibans:
            ibans.append(row["iban"])
        card = self._card_of(row, ibans, cards)
        label = AccountLookup.label(row)
        if card is None:
            key = self._new_key(row, cards)
            raw = {"kuerzel": key}
            path, comments = self.store.path_for(self.schema, key), ()
        else:
            raw = dict(card.values)
            path, comments = card.path, card.comments
        notes = self._apply(raw, row, ibans)
        updated = CardValidator(self.schema).card(raw, path, comments)
        if card is None:
            return AccountSyncItem(row["storage_key"], label, AccountSyncItem.NEW, updated,
                                   [n for n in updated.values if n != "kuerzel"], notes)
        changed = [n for n in dict.fromkeys([*card.values, *updated.values])
                   if card.values.get(n) != updated.values.get(n)]
        status = AccountSyncItem.CHANGED if changed else AccountSyncItem.UNCHANGED
        return AccountSyncItem(row["storage_key"], label, status, updated, changed, notes)

    @staticmethod
    def _card_of(row, ibans: list[str], cards: list[Card]) -> Card | None:
        accounts = [c for c in cards if c.kind == "konto"]
        by_key = next((c for c in accounts if c.get("db_konto") == row["storage_key"]), None)
        if by_key is not None:
            return by_key
        return next((c for c in accounts if not c.get("db_konto") and set(c.ibans()) & set(ibans)), None)

    def _apply(self, raw: dict, row, ibans: list[str]) -> list[str]:
        """raw updated in place; returns the notes about values kept against the database"""
        notes = []
        current = row["iban"]
        card_iban = Iban.normalize(raw.get("iban")) if isinstance(raw.get("iban"), str) else None
        if card_iban and current and card_iban not in ibans:
            notes.append(f"iban: die Karte nennt {card_iban}, die Datenbank kennt sie noch nicht - bleibt, "
                         f"{current} gilt als frühere IBAN")
            current = card_iban
        if current:
            raw["iban"] = current
        former = [*(raw.get("alte_iban") or []), *(i for i in ibans if i != current)]
        if former:
            raw["alte_iban"] = list(dict.fromkeys(Iban.normalize(i) if isinstance(i, str) else i for i in former))
        raw["kontonummer"] = row["account_number"]
        if current and Iban.german_account_number(current):
            raw["blz"] = Iban.german_bank_code(current)
        raw["db_konto"] = row["storage_key"]
        self._fill_valid_from(raw, card_iban, current)
        database = {"bank_kurz": row["bank"], "bic": row["bic"], "art": self.KINDS.get(row["kind"], "sonst"),
                    "geschlossen_am": row["closed_on"]}
        for name in self.FILL_IF_EMPTY:
            value = database[name]
            if not value:
                continue
            if raw.get(name) in (None, ""):
                raw[name] = value
            elif str(raw[name]).casefold() != str(value).casefold():
                hint = (f"; übernehmen mit 'papierkram karten setzen {raw['kuerzel']} art={value}'"
                        if name == "art" and str(raw[name]).casefold() == "sonst" else "")
                notes.append(f"{name}: die Karte sagt {raw[name]!s}, die Datenbank {value} - bleibt{hint}")
        return notes

    def _fill_valid_from(self, raw: dict, card_iban: str | None, current: str | None) -> None:
        """gueltig_ab from the first booking of the current IBAN when the card has none - or when the IBAN just
        changed and the card's date is exactly the one an earlier run took from the former IBAN"""
        if not current:
            return
        stated = raw.get("gueltig_ab")
        stated = stated.isoformat() if hasattr(stated, "isoformat") else (stated or None)
        if stated and not (card_iban and card_iban != current and stated == self.banking.iban_first_seen(card_iban)):
            return
        first_seen = self.banking.iban_first_seen(current)
        if first_seen:
            raw["gueltig_ab"] = first_seen

    def _new_key(self, row, cards: list[Card]) -> str:
        bank = re.sub(r"[^a-z0-9]+", "_", TextFolding.key(row["bank"])).strip("_") or "bank"
        key = f"{bank}_{self.KINDS.get(row['kind'], 'sonst')}"[:40]
        taken = {c.key for c in cards}
        if key in taken:
            key = f"{key}_{row['account_number']}"[:40]
        return key
