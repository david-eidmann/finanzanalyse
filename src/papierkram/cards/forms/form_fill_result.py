"""The outcome of 'karten formular fuellen': the planned changes, the template and roles used, the target, and
whether (and with which variant, where) the copy was signed."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from ..signature.signature_variant import SignatureVariant
from .field_change import FieldChange
from .form_template import FormTemplate
from .signature_placement import SignaturePlacement


@dataclasses.dataclass
class FormFillResult:
    source: Path
    target: Path
    template: FormTemplate | None
    roles: str
    changes: list[FieldChange]
    dry_run: bool
    signer: str | None = None
    variant: SignatureVariant | None = None
    placement: SignaturePlacement | None = None
    size: tuple[float, float] | None = None

    @property
    def signed(self) -> bool:
        return self.variant is not None

    def as_json(self) -> dict:
        return {"quelle": str(self.source), "ziel": str(self.target), "vorschau": self.dry_run,
                "vorlage": self.template.name if self.template else None, "rollen": self.roles,
                "felder": [c.as_json() for c in self.changes],
                "unterschrieben": self.signed and not self.dry_run, "unterschrift_geplant": self.signed,
                "unterschrift": None if not self.signed else {
                    "person": self.signer, "nr": self.variant.number, "stift": self.variant.pen,
                    "position": self.placement.describe()}}
