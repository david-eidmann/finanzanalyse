"""The text of one placeholder: '{heute:ttmmjjjj}' from the form's date, '{rolle.feld:format}' from the role's card
through CardFormatter ('' when the field is empty or the role open - the caller then tries the next candidate)."""
from __future__ import annotations

import datetime

from ..card_formatter import CardFormatter
from .form_error import FormError
from .role_bindings import RoleBindings
from .value_expression import ValueExpression
from .value_mask import ValueMask
from .value_reference import ValueReference


class FormValueResolver:
    def __init__(self, bindings: RoleBindings, formatter: CardFormatter, day: datetime.date):
        self.bindings = bindings
        self.formatter = formatter
        self.day = day

    def __call__(self, ref: ValueReference) -> str:
        if ref.is_today:
            fmt = ref.fmt or "iso"
            if fmt not in CardFormatter.DATE_FORMATS:
                raise FormError(f"{ref}: Format für ein Datum: {', '.join(CardFormatter.DATE_FORMATS)}")
            return CardFormatter.date(self.day, fmt)
        card = self.bindings.card_for(ref.source)
        return self.formatter.text(card, ref.field, ref.fmt) if card is not None else ""

    @staticmethod
    def sensitive(expression: ValueExpression) -> bool:
        return any(r.field in ValueMask.SENSITIVE_FIELDS for r in expression.references())
