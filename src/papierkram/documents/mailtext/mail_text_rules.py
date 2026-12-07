"""The rules which mail texts become documents: regeln/mailtexte.toml (committed; found in the rules
folder like regeln/archivquellen.toml - RulesRoot). The file explains its format to Gunnar.

Read strictly, failing closed: a missing or unreadable file, an unknown or missing table or key, a
value of the wrong type or a regular expression that does not compile is a MailTextError naming the
file and the key - never "no rule". Empty lists are allowed (an empty word list matches nothing).

load() adds Gunnar's private correspondents from settings.toml [mailtexte] korrespondenten
(CorrespondentList.from_config) - they are personal and never stand in the committed rules file - and the
mail module's finance rules (MailContext.finance_rules): a mail Gunnar wrote to a recipient whose domain alone
makes a mail finance relevant (FinanceRuleSet.domain_class) counts as a finance mail, the same criterion the
index applies to the sender of an incoming mail."""
from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

from ...analysis.rules_root import RulesRoot
from ...mail.finance_rule_set import FinanceRuleSet
from ...mail.mail_catalog_entry import MailCatalogEntry
from ...mail.mail_context import MailContext
from ..mailsource.address_exclusion import AddressExclusion
from .correspondent_list import CorrespondentList
from .mail_kind_rule import MailKindRule
from .mail_text_error import MailTextError

LIST, WORDS, BOOL, INT = "Liste von Texten", "Liste regulärer Ausdrücke", "true oder false", "ganze Zahl >= 0"


@dataclass(frozen=True)
class MailTextRules:
    FILE_NAME = "mailtexte.toml"
    TABLES = {
        "eigene_mails": {"ordner": LIST},
        "werbung": {"betreff": WORDS, "absender_muster": WORDS, "absender": LIST},
        "massenabsender": {"domains": LIST},
        "korrespondenz": {"aufnehmen": BOOL},
        "korrespondenten": {"adressen": LIST},
        "gespraech": {"pause_tage": INT, "postfach_domains": LIST},
        "zurueckhalten": {"message_ids": LIST, "betreff": LIST, "absender": LIST, "konten": LIST},
    }
    KIND_TABLE = "art"
    KIND_KEYS = {"name": "Text", "betreff": WORDS, "aufnehmen": BOOL, "massenabsender": '"auch" oder "nicht"',
                 "nur_finanzmails": BOOL, "stark": BOOL}
    MASS_VALUES = {"auch": True, "nicht": False}

    own_folders: tuple[str, ...]
    ad_subject: re.Pattern | None
    marketing_prefix: re.Pattern | None
    marketing_domains: frozenset[str]
    mass_domains: tuple[str, ...]
    kinds: tuple[MailKindRule, ...]
    take_correspondence: bool
    pause_days: int
    mailbox_domains: frozenset[str]
    hold_message_ids: tuple[str, ...]
    hold_subjects: tuple[str, ...]
    hold_senders: tuple[str, ...]
    hold_accounts: tuple[str, ...]
    correspondents: CorrespondentList                       # [korrespondenten] adressen (generic, committed)
    private_correspondents: CorrespondentList = CorrespondentList()   # settings.toml (load() only)
    finance_rules: FinanceRuleSet | None = None            # the mail module's rules (load() only; None = off)

    CORRESPONDENT, PRIVATE_CORRESPONDENT = "korrespondent", "korrespondent_privat"    # the rules' names
    SIDE_SUFFIX = {"": "", CorrespondentList.SENDER_ONLY: "_von",    # a 'von:' entry took it: korrespondent_von
                   CorrespondentList.OWN_RECIPIENT_ONLY: "_an"}      # an 'an:' entry: korrespondent_privat_an

    # --- loading -------------------------------------------------------------------------------------
    @classmethod
    def load(cls, ctx) -> "MailTextRules":
        rules = cls.from_file(RulesRoot.from_context(ctx).path / cls.FILE_NAME)
        return replace(rules, private_correspondents=CorrespondentList.from_config(ctx.config),
                       finance_rules=MailContext(ctx).finance_rules())

    @classmethod
    def from_file(cls, path: Path | str) -> "MailTextRules":
        path = Path(path)
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise MailTextError(f"{path}: fehlt - ohne die Regeln der Mailtexte wird nichts ausgewählt; die Datei "
                                "aus dem Repository wiederherstellen") from None
        except OSError as e:
            raise MailTextError(f"{path}: nicht lesbar ({e.strerror or type(e).__name__})") from None
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise MailTextError(f"{path.name}: kein gültiges TOML ({e})") from None
        return cls.from_data(data, path.name)

    @classmethod
    def from_data(cls, data: dict, where: str = FILE_NAME) -> "MailTextRules":
        known = (*cls.TABLES, cls.KIND_TABLE)
        for table in data:
            if table not in known:
                raise MailTextError(f"{where}: unbekannte Tabelle [{table}] (erlaubt: {', '.join(known)})")
        v = {table: cls._table(data, table, keys, where) for table, keys in cls.TABLES.items()}
        kinds = cls._kinds(data.get(cls.KIND_TABLE), where)
        fold = cls.fold
        return cls(
            own_folders=tuple(fold(f) for f in v["eigene_mails"]["ordner"]),
            ad_subject=cls._words(v["werbung"]["betreff"], where, "[werbung] betreff"),
            marketing_prefix=cls._compile(r"^(" + "|".join(v["werbung"]["absender_muster"]) + r")\.",
                                          where, "[werbung] absender_muster")
            if v["werbung"]["absender_muster"] else None,
            marketing_domains=frozenset(fold(d) for d in v["werbung"]["absender"]),
            mass_domains=tuple(fold(d).lstrip(".") for d in v["massenabsender"]["domains"]),
            kinds=kinds,
            take_correspondence=v["korrespondenz"]["aufnehmen"],
            pause_days=v["gespraech"]["pause_tage"],
            mailbox_domains=frozenset(fold(d) for d in v["gespraech"]["postfach_domains"]),
            hold_message_ids=tuple(m.strip("<>") for m in v["zurueckhalten"]["message_ids"]),
            hold_subjects=v["zurueckhalten"]["betreff"], hold_senders=v["zurueckhalten"]["absender"],
            hold_accounts=v["zurueckhalten"]["konten"],
            correspondents=CorrespondentList(v["korrespondenten"]["adressen"], f"{where}: [korrespondenten] adressen"))

    @classmethod
    def _table(cls, data: dict, table: str, keys: dict[str, str], where: str) -> dict:
        content = data.get(table)
        if content is None:
            raise MailTextError(f"{where}: Tabelle [{table}] fehlt - jede Tabelle muss in der Datei stehen")
        if not isinstance(content, dict):
            raise MailTextError(f"{where}: [{table}] muss eine Tabelle sein")
        return cls._keys(content, keys, where, f"[{table}]")

    @classmethod
    def _keys(cls, content: dict, keys: dict[str, str], where: str, label: str) -> dict:
        for key in content:
            if key not in keys:
                raise MailTextError(f"{where}: {label} {key}: unbekannter Schlüssel (erlaubt: {', '.join(keys)})")
        values = {}
        for key, kind in keys.items():
            if key not in content:
                raise MailTextError(f"{where}: {label} {key} fehlt - jeder Schlüssel muss in der Datei stehen")
            values[key] = cls._value(content[key], kind, where, f"{label} {key}")
        return values

    @classmethod
    def _value(cls, value, kind: str, where: str, label: str):
        if kind in (LIST, WORDS):
            if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
                raise MailTextError(f"{where}: {label}: {kind} erwartet (keine leeren Texte)")
            if kind == WORDS:
                for fragment in value:
                    cls._compile(fragment, where, f"{label} {fragment!r}")
                return tuple(value)
            return tuple(x.strip() for x in value)
        if kind == BOOL:
            if not isinstance(value, bool):
                raise MailTextError(f"{where}: {label}: {kind} erwartet")
            return value
        if kind == INT:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise MailTextError(f"{where}: {label}: {kind} erwartet")
            return value
        if kind == "Text":
            if not isinstance(value, str) or not value.strip():
                raise MailTextError(f"{where}: {label}: Text erwartet")
            return value.strip()
        if value not in cls.MASS_VALUES:                   # massenabsender
            raise MailTextError(f"{where}: {label}: {kind} erwartet, nicht {value!r}")
        return cls.MASS_VALUES[value]

    @classmethod
    def _kinds(cls, content, where: str) -> tuple[MailKindRule, ...]:
        if content is None:
            raise MailTextError(f"{where}: [[{cls.KIND_TABLE}]] fehlt - ohne Arten wird nichts ausgewählt")
        if not isinstance(content, list) or not all(isinstance(x, dict) for x in content):
            raise MailTextError(f"{where}: [[{cls.KIND_TABLE}]] muss eine Liste von Tabellen sein")
        kinds = []
        for number, table in enumerate(content, 1):
            label = f"[[{cls.KIND_TABLE}]] Nr. {number}"
            v = cls._keys(table, cls.KIND_KEYS, where, label)
            if not v["betreff"]:
                raise MailTextError(f"{where}: {label} ({v['name']}) betreff ist leer - eine Art braucht Stichwörter")
            kinds.append(MailKindRule(
                name=v["name"], pattern=cls._words(v["betreff"], where, f"{label} betreff"), take=v["aufnehmen"],
                from_mass_senders=v["massenabsender"], finance_only=v["nur_finanzmails"], strong=v["stark"]))
        if not kinds:
            raise MailTextError(f"{where}: [[{cls.KIND_TABLE}]] ist leer - ohne Arten wird nichts ausgewählt")
        return tuple(kinds)

    @classmethod
    def _words(cls, fragments: tuple[str, ...], where: str, label: str) -> re.Pattern | None:
        """the fragments as one pattern matched at a word start (kinds.py rx()); None for no fragments"""
        if not fragments:
            return None
        return cls._compile(r"(?<![\w])(" + "|".join(fragments) + r")", where, label)

    @staticmethod
    def _compile(pattern: str, where: str, label: str) -> re.Pattern:
        try:
            return re.compile(pattern, re.I)
        except re.error as e:
            raise MailTextError(f"{where}: {label}: kein gültiger regulärer Ausdruck ({e})") from None

    # --- predicates ----------------------------------------------------------------------------------
    @staticmethod
    def fold(text: str) -> str:
        return unicodedata.normalize("NFC", (text or "").strip()).casefold()

    def is_own(self, entry: MailCatalogEntry) -> bool:
        """Gunnar wrote it: a live copy lies in a folder whose name contains a part of [eigene_mails] ordner"""
        return any(part in self.fold(folder) for _, folder in entry.places for part in self.own_folders)

    def is_marketing_sender(self, domain: str) -> bool:
        domain = self.fold(domain)
        return bool(self.marketing_prefix and self.marketing_prefix.match(domain)) or domain in self.marketing_domains

    def correspondent(self, entry: MailCatalogEntry, own: bool = False) -> tuple[str, str] | None:
        """(rule name, entry as written) when an address of the mail (sender, To, Cc) is a listed
        correspondent, for a 'von:' entry only the sender (rule name + '_von'), for an 'an:' entry only a
        recipient of a mail Gunnar wrote (own; rule name + '_an') - the private list first; None otherwise"""
        own_recipients = entry.recipients if own else ()
        for name, listed in ((self.PRIVATE_CORRESPONDENT, self.private_correspondents),
                             (self.CORRESPONDENT, self.correspondents)):
            hit = listed.match(entry.addresses, entry.from_addr, own_recipients)
            if hit is not None:
                written, side = hit
                return name + self.SIDE_SUFFIX[side], written
        return None

    def finance_recipient(self, entry: MailCatalogEntry) -> str | None:
        """the finance class of the first recipient (To, Cc) whose domain alone makes a mail finance relevant
        (FinanceRuleSet.domain_class); None without one or without finance rules - asked for mails Gunnar wrote"""
        if self.finance_rules is None:
            return None
        addresses = sorted({a for r in entry.recipients for a in AddressExclusion.ADDRESS.findall(r)})
        found = (self.finance_rules.domain_class(address.rpartition("@")[2]) for address in addresses)
        return next((name for name in found if name is not None), None)

    def is_mass_sender(self, domain: str) -> bool:
        """the domain is one of [massenabsender] domains or a sub-domain of one"""
        domain = self.fold(domain)
        return any(domain == d or domain.endswith("." + d) for d in self.mass_domains)
