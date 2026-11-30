"""The identity of the other side of a booking, independent of how the bank spelled it.

key is stable and built from the strongest fact available (docs/analysis.md, "Gegenpartei"):
  via:<intermediary>:<normalised merchant>   paid through PayPal, Klarna, a card acquirer ... and the
                                             purpose names the merchant
  cid:<creditor id>                          SEPA creditor id (optionally '/<mandate>' is NOT part of it)
  iban:<IBAN>                                IBAN of the payee, if it belongs to one payee only
  name:<normalised name>                     nothing better than the name
  wkn:<WKN>                                  a security bought or sold on a clearing account
  bank:<normalised booking text>             the bank itself, bookings without a counterparty (fees, interest)
  own:<account id>                           a transfer to or from an own account
  int:<intermediary>                         an intermediary whose merchant could not be read
aliases holds every key that leads to this identity (a payee first seen by name only and later with
an IBAN keeps being found), so decisions stored under an old key still match."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Counterparty:
    key: str
    name: str                              # display name, e.g. 'Edeka Richter'
    basis: str                             # intermediary | creditor_id | iban | name | security | bank | own_account
    via: str | None = None                 # label of the intermediary ('PayPal'), also when unresolved
    resolved: bool = True                  # False: only the intermediary is known, not the merchant
    aliases: frozenset[str] = field(default_factory=frozenset, compare=False)

    def matches(self, key: str) -> bool:
        return key == self.key or key in self.aliases
