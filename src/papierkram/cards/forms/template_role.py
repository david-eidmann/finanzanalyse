"""A role of a form template ('konto', 'kontoinhaber', 'versicherungsnehmer'): which kind of card fills it, whether
the call may leave it open, where it comes from when the call does not name it ('konto.inhaber': the only holder
of the account) and when it counts as open although named (nur_wenn_anders_als: the same card as another role -
a SEPA mandate asks for the policy holder only when he is not the account holder)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class TemplateRole:
    name: str
    kind: str                              # 'person' | 'konto'
    optional: bool = False
    default_from: tuple[str, str] | None = None   # (role, kuerzel field), e.g. ('konto', 'inhaber')
    unless_same_as: str | None = None
    help: str = ""
