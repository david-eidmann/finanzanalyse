"""A template for one kind of form (regeln/formulare/<name>.toml, committed; docs/karten.md "Vorlagen"): roles,
text fields with their candidates, check box rules, the fields the call must set and where the signature goes.
It holds field names, placeholders and positions - never a value of a card. A template recognises a form by its
field names: every field it names must exist in the form."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from .box_rule import BoxRule
from .signature_placement import SignaturePlacement
from .template_role import TemplateRole
from .template_value import TemplateValue


@dataclasses.dataclass(frozen=True)
class FormTemplate:
    name: str
    path: Path
    title: str
    roles: dict[str, TemplateRole]
    values: dict[str, TemplateValue]
    boxes: dict[str, BoxRule]
    required: tuple[str, ...] = ()
    signer: str | None = None                       # the role whose card signs
    placement: SignaturePlacement | None = None

    def field_names(self) -> list[str]:
        """every form field the template names, in file order"""
        return list(dict.fromkeys([*self.values, *self.boxes, *self.required]))

    def missing_in(self, form_fields: set[str]) -> list[str]:
        """the template's fields the form lacks ([] = the template fits the form)"""
        return [n for n in self.field_names() if n not in form_fields]
