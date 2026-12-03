"""What 'papierkram konto schliessen|oeffnen' changed on one account."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class ClosingChange:
    label: str                       # 'Girokonto Sparkasse 4711'
    closed_on: str | None            # now (ISO), None: open
    previous: str | None             # before the command
