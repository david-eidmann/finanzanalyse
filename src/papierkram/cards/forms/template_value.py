"""The value a form template gives one text field: candidates in order of preference (the first that has all its
placeholders filled and fits the field's MaxLen wins) and whether the field may stay as it is when none has a
value."""
from __future__ import annotations

import dataclasses

from .value_expression import ValueExpression


@dataclasses.dataclass(frozen=True)
class TemplateValue:
    candidates: tuple[ValueExpression, ...]
    optional: bool = False

    def roles(self) -> set[str]:
        return {r.source for c in self.candidates for r in c.references() if not r.is_today}
