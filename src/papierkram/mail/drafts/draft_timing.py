"""The waits of 'mail entwurf speichern', counted in attempts so a test with a no-op sleep runs instantly:
the window is looked for window_polls times every window_poll_s, then the window gets settle_s to load its text,
then the index is refreshed save_polls times every save_poll_s until the draft is there. slack_s: how much
earlier than the start of a save a draft's Date may be and still count (clock and second rounding)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DraftTiming:
    window_polls: int = 20
    window_poll_s: float = 1.0
    settle_s: float = 2.0
    save_polls: int = 15
    save_poll_s: float = 2.0
    slack_s: int = 120
