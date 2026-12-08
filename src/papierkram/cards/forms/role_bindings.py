"""Which card plays which role of a form: the roles named on the command line (ROLLE=kuerzel, also a person's
rolle such as 'ich'), then the roles a template derives (vorgabe = "konto.inhaber": the only holder of the bound
account), then the roles that count as open although bound (nur_wenn_anders_als: the same card as another role).
Without a template every ROLLE=kuerzel of the call is a free role. card_for() also answers a card's kuerzel or a
person's rolle directly, for values typed on the command line ('{ich.name}')."""
from __future__ import annotations

from ..card import Card
from ..card_error import CardError
from ..card_store import CardStore
from .form_error import FormError
from .form_template import FormTemplate


class RoleBindings:
    def __init__(self, store: CardStore, template: FormTemplate | None, given: dict[str, str]):
        self.store = store
        self.template = template
        self.cards: dict[str, Card] = {}
        self.open: dict[str, str] = {}          # role -> why it is open
        self._bind(given)

    def card_for(self, source: str) -> Card | None:
        if source in self.cards:
            return self.cards[source]
        if source in self.open:
            return None
        try:
            return self.store.get(source)
        except CardError:
            raise FormError(f"{{{source}.…}}: keine Rolle und keine Karte {source!r}") from None

    def describe(self) -> str:
        parts = [f"{role}={card.key}" for role, card in self.cards.items()]
        parts += [f"{role} offen ({why})" for role, why in self.open.items()]
        return ", ".join(parts) or "keine"

    def _bind(self, given: dict[str, str]) -> None:
        roles = self.template.roles if self.template else {}
        for role, name in given.items():
            card = self._lookup(role, name)
            spec = roles.get(role)
            if spec is not None and card.kind != spec.kind:
                raise FormError(f"{role}={name}: die Rolle braucht eine Karte der Art {spec.kind}, {card.key} ist "
                                f"{card.kind}")
            self.cards[role] = card
        for spec in roles.values():
            if spec.name in self.cards or spec.default_from is None:
                continue
            source, field = spec.default_from
            if source not in self.cards:
                continue
            keys = self.cards[source].get(field) or []
            if len(keys) == 1:
                self.cards[spec.name] = self._lookup(spec.name, keys[0])
            elif len(keys) > 1 and not spec.optional:
                raise FormError(f"die Rolle {spec.name} folgt aus {source}.{field}, dort stehen mehrere "
                                f"({', '.join(keys)}) - bitte {spec.name}=KUERZEL angeben")
        for spec in roles.values():
            if spec.name not in self.cards:
                if not spec.optional:
                    hint = f" ({spec.help})" if spec.help else ""
                    raise FormError(f"die Vorlage {self.template.name} braucht die Rolle {spec.name}{hint} - "
                                    f"angeben als {spec.name}=KUERZEL")
                self.open[spec.name] = "nicht angegeben"
            elif spec.unless_same_as in self.cards and self.cards[spec.unless_same_as].key == self.cards[spec.name].key:
                del self.cards[spec.name]
                self.open[spec.name] = f"dieselbe Karte wie {spec.unless_same_as}"

    def _lookup(self, role: str, name: str) -> Card:
        try:
            return self.store.get(name)
        except CardError as e:
            raise FormError(f"{role}={name}: {e}") from None
