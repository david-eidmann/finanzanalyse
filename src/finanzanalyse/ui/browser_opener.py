"""Opens the page in the default browser (webbrowser.open). Tests pass their own 'open' and never start a
browser. A browser that does not start is no failure: the console shows the address anyway."""
from __future__ import annotations

import logging
import webbrowser
from typing import Callable

log = logging.getLogger("finanzanalyse.ui.browser")


class BrowserOpener:
    def __init__(self, open_url: Callable[[str], bool] | None = None):
        self._open = open_url or webbrowser.open

    def open(self, url: str) -> bool:
        try:
            opened = bool(self._open(url))
        except Exception as e:  # noqa: BLE001 - webbrowser raises whatever the platform's launcher raises
            log.warning("browser not started: %s", type(e).__name__)
            return False
        if not opened:
            log.warning("browser not started (webbrowser.open returned False)")
        return opened
