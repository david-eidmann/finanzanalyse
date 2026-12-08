"""What --unterschrift asks for: where (None: the template's place), from which pen a variant is drawn, or one
given number."""
from __future__ import annotations

import dataclasses

from ..signature.signature_chooser import SignatureChooser
from .signature_placement import SignaturePlacement


@dataclasses.dataclass(frozen=True)
class SignRequest:
    placement: SignaturePlacement | None = None     # None: the template's
    pen: str = SignatureChooser.DEFAULT_PEN
    number: int | None = None
