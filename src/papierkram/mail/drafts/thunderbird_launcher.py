"""Starts 'thunderbird.exe -compose <argument>' (argument list, no shell). With Thunderbird already running the
new process hands the request to it and ends; a compose window opens. Nothing is sent. Tests replace
open_compose."""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from .compose_argument import ComposeArgument
from .draft_error import DraftError

log = logging.getLogger("papierkram.mail.drafts")


class ThunderbirdLauncher:
    def __init__(self, executable: Path):
        self.executable = Path(executable)

    def open_compose(self, argument: ComposeArgument) -> None:
        log.info("thunderbird -compose for subject %r", argument.subject)
        try:
            subprocess.Popen([str(self.executable), "-compose", argument.text()], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        except OSError as e:
            raise DraftError(f"{self.executable} ließ sich nicht starten ({e})", window_open=False) from None
