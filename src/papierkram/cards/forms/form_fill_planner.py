"""Decides the value of every field before anything is written (so a fault leaves no half-filled file):

- FELD=wert of the call wins over the template; the value may hold placeholders ('{konto.iban}'); a check box takes
  ja/an/nein/aus or a state name.
- [vorlage] pflicht: the call must set these fields.
- A template text field takes its first candidate whose placeholders all have a value and which fits the field's
  MaxLen. Too long for every candidate is an error with field, length and values - never cut off. A candidate whose
  role is open is not tried; when all are, the field stays as it is ('ausgelassen').
- A template check box: on (its own 'on' state, e.g. /Ja) or /Off by the rule; a box whose role is open stays.
- Every other field keeps the value the form has ('bleibt' when it has one).
Sensitive values (IBAN, kontonummer, steuer_id, geburtsdatum, blz) are marked for masked output."""
from __future__ import annotations

from ..card_formatter import CardFormatter
from .box_rule import BoxRule
from .field_change import FieldChange
from .form_error import FormError
from .form_field import FormField
from .form_template import FormTemplate
from .form_value_resolver import FormValueResolver
from .role_bindings import RoleBindings
from .template_value import TemplateValue
from .value_expression import ValueExpression
from .value_mask import ValueMask


class FormFillPlanner:
    ON_WORDS = ("ja", "an", "x", "true", "1")
    OFF_WORDS = ("nein", "aus", "false", "0", "off")

    def __init__(self, fields: list[FormField], template: FormTemplate | None, bindings: RoleBindings,
                 resolver: FormValueResolver, formatter: CardFormatter):
        self.fields = {f.name: f for f in fields}
        self.order = [f.name for f in fields]
        self.template = template
        self.bindings = bindings
        self.resolver = resolver
        self.formatter = formatter

    def plan(self, assignments: dict[str, str]) -> list[FieldChange]:
        changes: dict[str, FieldChange] = {}
        for name, raw in assignments.items():
            changes[name] = self._assigned(self._field(name, "Aufruf"), raw)
        if self.template is not None:
            missing = [n for n in self.template.required if n not in assignments]
            if missing:
                raise FormError(f"die Vorlage {self.template.name} verlangt beim Aufruf: "
                                + ", ".join(f"{n}=…" for n in missing))
            for name, value in self.template.values.items():
                if name not in changes:
                    changes[name] = self._from_template(self._field(name, "Vorlage", FormField.TEXT), value)
            for name, rule in self.template.boxes.items():
                if name not in changes:
                    changes[name] = self._box(self._field(name, "Vorlage", FormField.CHECKBOX), rule)
        for name in self.order:
            field = self.fields[name]
            if name not in changes and field.value not in (None, "", FormField.OFF):
                changes[name] = FieldChange(field, FieldChange.KEPT, sensitive=ValueMask.is_iban(field.value))
        return [changes[n] for n in self.order if n in changes]

    # --- one field -----------------------------------------------------------------------
    def _field(self, name: str, where: str, kind: str | None = None) -> FormField:
        field = self.fields.get(name)
        if field is None:
            raise FormError(f"{where}: das Formular hat kein Feld {name!r} - 'papierkram karten formular felder PDF' "
                            "zeigt die Felder (und eine Rolle der Vorlage wäre ROLLE=kuerzel)")
        if not field.fillable:
            raise FormError(f"Feld {name!r} ist ein {field.kind} - füllen kann das Programm nur Textfelder und "
                            "Ankreuzfelder")
        if kind is not None and field.kind != kind:
            raise FormError(f"{where}: Feld {name!r} ist ein {field.kind}, die Vorlage behandelt es als {kind}")
        return field

    def _assigned(self, field: FormField, raw: str) -> FieldChange:
        if field.kind == FormField.CHECKBOX:
            return FieldChange.of(field, self._state(field, raw), "aufruf")
        expression = ValueExpression(raw)
        value = expression.render(self.resolver)
        if value is None:
            raise FormError(f"Feld {field.name!r}: {raw!r} - ein Platzhalter hat keinen Wert (Karte oder Rolle "
                            "prüfen)")
        sensitive = FormValueResolver.sensitive(expression)
        self._fits(field, [(raw, value)], sensitive)
        return FieldChange.of(field, value, "aufruf", sensitive)

    def _from_template(self, field: FormField, value: TemplateValue) -> FieldChange:
        open_roles = self.bindings.open
        usable = [c for c in value.candidates
                  if not {r.source for r in c.references() if not r.is_today} & open_roles.keys()]
        if not usable:
            why = ", ".join(f"{r} {open_roles[r]}" for r in sorted(value.roles() & open_roles.keys()))
            return FieldChange(field, FieldChange.SKIPPED, note=f"Rolle offen: {why}",
                               sensitive=ValueMask.is_iban(field.value))
        empty, too_long = [], []
        for candidate in usable:
            text = candidate.render(self.resolver)
            sensitive = FormValueResolver.sensitive(candidate)
            if text is None:
                empty.append(candidate.text)
            elif field.max_len is not None and len(text) > field.max_len:
                too_long.append((candidate.text, text, sensitive))
            else:
                skipped = [f"{t} leer" for t in empty] + [f"{t} zu lang ({len(v)})" for t, v, _ in too_long]
                note = ("statt " + ", ".join(skipped)) if skipped else ""
                return FieldChange.of(field, text, "vorlage", sensitive, note)
        if too_long:
            self._fits(field, [(t, v) for t, v, _ in too_long], any(s for _, _, s in too_long))
        if value.optional:
            return FieldChange(field, FieldChange.KEPT, note="kein Wert: " + ", ".join(empty),
                               sensitive=ValueMask.is_iban(field.value))
        raise FormError(f"Feld {field.name!r}: kein Kandidat hat einen Wert ({', '.join(empty)} leer) - Gunnar, "
                        "die Karte ergänzen mit 'papierkram karten setzen KUERZEL feld=wert' oder den Wert beim "
                        f"Aufruf angeben: \"{field.name}=…\"")

    def _fits(self, field: FormField, tried: list[tuple[str, str]], sensitive: bool) -> None:
        if field.max_len is None or all(len(v) <= field.max_len for _, v in tried):
            return
        shown = "; ".join(f"{t} = {ValueMask.show(v, sensitive)!r} hat {len(v)} Zeichen" for t, v in tried)
        raise FormError(f"Feld {field.name!r} fasst höchstens {field.max_len} Zeichen: {shown} - Gunnar, eine "
                        "Kurzform auf der Karte (z. B. bank_formular) oder den Wert beim Aufruf angeben")

    def _box(self, field: FormField, rule: BoxRule) -> FieldChange:
        if rule.fixed is not None:
            return FieldChange.of(field, self._on(field) if rule.fixed else FormField.OFF, "vorlage")
        if rule.role in self.bindings.open:
            return FieldChange(field, FieldChange.SKIPPED, note=f"Rolle offen: {rule.role} {self.bindings.open[rule.role]}")
        card = self.bindings.cards[rule.role]
        value = self.formatter.text(card, rule.field)
        if not value:
            raise FormError(f"Ankreuzfeld {field.name!r}: Feld {rule.field!r} der Karte {card.key} ist leer - "
                            f"setzen mit 'papierkram karten setzen {card.key} {rule.field}=…'")
        on = value.casefold() in {e.casefold() for e in rule.equals}
        return FieldChange.of(field, self._on(field) if on else FormField.OFF, "vorlage")

    def _state(self, field: FormField, raw: str) -> str:
        word = raw.strip()
        if word.casefold() in self.ON_WORDS:
            return self._on(field)
        if word.casefold() in self.OFF_WORDS:
            return FormField.OFF
        name = word if word.startswith("/") else "/" + word
        if name in field.states:
            return name
        raise FormError(f"Ankreuzfeld {field.name!r}: {raw!r} - erwartet ja/nein oder einen Zustand "
                        f"({', '.join(field.states) or 'keine'})")

    @staticmethod
    def _on(field: FormField) -> str:
        if field.on_state is None:
            raise FormError(f"Ankreuzfeld {field.name!r}: kein eindeutiger Zustand für 'an' (Zustände: "
                            f"{', '.join(field.states) or 'keine'})")
        return field.on_state
