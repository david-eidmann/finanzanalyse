"""Reads regeln/kategorien.toml and regeln/regeln.toml strictly into a RuleSet. Every violation (unknown
key or value, child before its parent, duplicate name, invalid regex, unknown category) is an
AnalysisError naming file, entry and key - a typo must never silently change the categorisation."""
from __future__ import annotations

from ..core.errors import MoneyParseError
from ..core.money import Money
from .category import Category
from .rule import Rule
from .rule_set import RuleSet
from .rules_root import RulesRoot
from .toml_entry import TomlEntry


class RuleFiles:
    KINDS = {"ausgabe": "expense", "einnahme": "income", "umbuchung": "transfer", "neutral": "neutral"}
    INSURANCE_KINDS = ("kfz", "haftpflicht", "hausrat", "wohngebaeude", "rechtsschutz", "bu", "risikoleben",
                       "leben", "kranken", "unfall", "reise", "tier")
    ACCOUNT_KINDS = ("giro", "loan", "clearing", "savings", "depot", "credit_card", "other")
    DIRECTIONS = {"soll": "debit", "haben": "credit"}
    ANY_OWN_ACCOUNT = "beliebig"
    CATEGORY_KEYS = ("name", "art", "rolle", "fix", "versicherungsart")
    RULE_KEYS = ("name", "kategorie", "gegenpartei", "ueber", "zweck", "buchungstext", "glaeubiger_id", "iban",
                 "mandat", "richtung", "konto_art", "eigenes_gegenkonto", "betrag_min", "betrag_max")
    MAX_DEPTH = 2

    def __init__(self, root: RulesRoot):
        self.root = root

    def load(self) -> RuleSet:
        categories = self._categories()
        rules = self._rules(categories)
        return RuleSet(categories.values(), rules)

    # --- kategorien.toml ---------------------------------------------------------------
    def _categories(self) -> dict[str, Category]:
        path = self.root.categories_file
        entries = self._entries(path, "kategorie")
        result: dict[str, Category] = {}
        for index, table in enumerate(entries, 1):
            e = TomlEntry(path, f"[[kategorie]] Nr. {index}", table)
            name = e.text("name", required=True)
            e.label += f" '{name}'"
            e.check_keys(self.CATEGORY_KEYS)
            result_path = self._category_path(e, name)
            if result_path in result:
                raise e.error("name", "Kategorie kommt doppelt vor")
            parent = None
            if "/" in result_path:
                parent = result.get(result_path.rsplit("/", 1)[0])
                if parent is None:
                    raise e.error("name", f"Oberkategorie '{result_path.rsplit('/', 1)[0]}' muss vorher "
                                          "als eigener Eintrag stehen")
            kind = e.choice("art", self.KINDS) or (parent.kind if parent else None)
            role = e.text("rolle") or (parent.role if parent else None)
            if kind is None:
                raise e.error("art", f"fehlt (erlaubt: {', '.join(self.KINDS)})")
            if role is None:
                raise e.error("rolle", "fehlt")
            if role not in Category.ROLES:
                raise e.error("rolle", f"unbekannte Rolle {role!r} (erlaubt: {', '.join(Category.ROLES)})")
            fixed = e.flag("fix")
            insurance = e.text("versicherungsart")
            if insurance is not None:
                if role != "versicherung":
                    raise e.error("versicherungsart", "nur bei rolle 'versicherung' erlaubt")
                if insurance not in self.INSURANCE_KINDS:
                    raise e.error("versicherungsart", f"unbekannter Wert {insurance!r} "
                                                      f"(erlaubt: {', '.join(self.INSURANCE_KINDS)})")
            result[result_path] = Category(
                path=result_path, kind=kind, role=role,
                fixed=fixed if fixed is not None else (parent.fixed if parent else False),
                insurance_kind=insurance)
        unclear = [c.path for c in result.values() if c.is_unclear]
        if len(unclear) != 1:
            raise TomlEntry(path, "Datei", {}).error(
                "rolle", f"genau eine Kategorie mit rolle 'unklar' nötig, gefunden: {', '.join(unclear) or 'keine'}")
        return result

    def _category_path(self, e: TomlEntry, name: str) -> str:
        parts = [p.strip() for p in name.split("/")]
        if any(not p for p in parts):
            raise e.error("name", "leerer Teil im Pfad (Form: 'Oberkategorie' oder 'Oberkategorie/Unterkategorie')")
        if len(parts) > self.MAX_DEPTH:
            raise e.error("name", f"höchstens {self.MAX_DEPTH} Ebenen (Oberkategorie/Unterkategorie)")
        return "/".join(parts)

    # --- regeln.toml -------------------------------------------------------------------
    def _rules(self, categories: dict[str, Category]) -> list[Rule]:
        path = self.root.rules_file
        result: list[Rule] = []
        names: set[str] = set()
        for index, table in enumerate(self._entries(path, "regel"), 1):
            e = TomlEntry(path, f"[[regel]] Nr. {index}", table)
            name = e.text("name", required=True)
            e.label = f"[[regel]] '{name}'"
            e.check_keys(self.RULE_KEYS)
            if name in names:
                raise e.error("name", "Regelname kommt doppelt vor (Namen müssen eindeutig sein)")
            names.add(name)
            target = e.text("kategorie", required=True)
            if target not in categories:
                raise e.error("kategorie", f"unbekannte Kategorie {target!r} (nicht in kategorien.toml)")
            own = e.text("eigenes_gegenkonto")
            if own is not None:
                own = own.lower()
                if own == self.ANY_OWN_ACCOUNT:
                    own = Rule.ANY
                elif own not in self.ACCOUNT_KINDS:
                    raise e.error("eigenes_gegenkonto", f"unbekannte Konto-Art {own!r} (erlaubt: "
                                                        f"{self.ANY_OWN_ACCOUNT}, {', '.join(self.ACCOUNT_KINDS)})")
            account_kind = e.choice("konto_art", {k: k for k in self.ACCOUNT_KINDS})
            low, high = self._cents(e, "betrag_min"), self._cents(e, "betrag_max")
            if low is not None and high is not None and low > high:
                raise e.error("betrag_min", "größer als betrag_max")
            fields = dict(
                counterparty_pattern=e.pattern("gegenpartei"), via_pattern=e.pattern("ueber"),
                purpose_pattern=e.pattern("zweck"), booking_text_pattern=e.pattern("buchungstext"),
                creditor_id=self._compact(e.text("glaeubiger_id")), counterparty_iban=self._compact(e.text("iban")),
                mandate_reference=e.text("mandat"), account_kind=account_kind, own_account_kind=own,
                amount_min_cents=low, amount_max_cents=high)
            if all(v is None for v in fields.values()):
                raise e.error("", "braucht mindestens eine Bedingung außer 'richtung' (sonst träfe sie alles)")
            result.append(Rule(name=name, category=categories[target], position=index,
                               direction=e.choice("richtung", self.DIRECTIONS), **fields))
        return result

    @staticmethod
    def _cents(e: TomlEntry, key: str) -> int | None:
        text = e.text(key)
        if text is None:
            return None
        try:
            return Money.parse_cents(text)
        except MoneyParseError as err:
            raise e.error(key, str(err)) from None

    @staticmethod
    def _compact(text: str | None) -> str | None:
        return text.replace(" ", "").upper() if text else None

    # --- both --------------------------------------------------------------------------
    @staticmethod
    def _entries(path, table_name: str) -> list:
        data = TomlEntry.load(path)
        unknown = sorted(set(data) - {table_name})
        if unknown:
            raise TomlEntry(path, "Datei", {}).error(unknown[0], f"unbekannter Schlüssel (erlaubt: [[{table_name}]])")
        entries = data.get(table_name, [])
        if not isinstance(entries, list):
            raise TomlEntry(path, "Datei", {}).error(table_name, f"als [[{table_name}]] (Liste von Tabellen) erwartet")
        return entries
