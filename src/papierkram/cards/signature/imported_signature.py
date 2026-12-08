"""One place of an imported sheet: what was found there, the pen it gets and the stored variant (None in a dry
run and for what was left out)."""
from __future__ import annotations

import dataclasses

from .sheet_finding import SheetFinding
from .signature_variant import SignatureVariant


@dataclasses.dataclass
class ImportedSignature:
    finding: SheetFinding
    pen: str
    variant: SignatureVariant | None = None      # None in a dry run and for what was left out
