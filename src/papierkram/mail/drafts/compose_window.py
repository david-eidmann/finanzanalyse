"""Thunderbird's compose window for one subject, driven through UI Automation by compose_window.ps1 (Windows
PowerShell): count the windows titled '<prefix><subject>', press the save button, close the window. The focus is
never taken and nothing is typed (SetForegroundWindow/SendKeys are blocked while Gunnar works elsewhere).

The subject and the other values go to the script as arguments, never into script code. The script prints one
line of JSON. Tests replace count/save/close (or _run)."""
from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
from pathlib import Path

from .draft_error import DraftError
from .window_action import WindowAction

log = logging.getLogger("papierkram.mail.drafts")


class ComposeWindow:
    SCRIPT = Path(__file__).with_name("compose_window.ps1")
    TITLE_PREFIX = "Write: "      # Thunderbird's English title 'Write: <subject> - Thunderbird'
    TIMEOUT_SECONDS = 60
    CLOSE_WAIT_MS = 2000

    def __init__(self, subject: str, prefix: str = TITLE_PREFIX):
        self.subject = subject
        self.prefix = prefix

    @staticmethod
    def powershell() -> Path:
        return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / \
            "powershell.exe"

    def count(self) -> int:
        action = self._run("count")
        if not action.done:
            raise DraftError(f"UI-Automation konnte die Fenster nicht zählen ({action.reason})", window_open=None)
        return action.windows

    def save(self) -> WindowAction:
        return self._run("save")

    def close(self) -> WindowAction:
        return self._run("close")

    def command(self, action: str) -> list[str]:
        """the texts go base64 (UTF-8): powershell -File would read a leading '-' as a parameter name and
        mangles embedded quotes - base64 has neither"""
        return [str(self.powershell()), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-File", str(self.SCRIPT), "-Action", action, "-SubjectBase64", self._b64(self.subject),
                "-PrefixBase64", self._b64(self.prefix), "-CloseWaitMs", str(self.CLOSE_WAIT_MS)]

    @staticmethod
    def _b64(text: str) -> str:
        return base64.b64encode(text.encode("utf-8")).decode("ascii")

    def _run(self, action: str) -> WindowAction:
        try:
            done = subprocess.run(self.command(action), capture_output=True, timeout=self.TIMEOUT_SECONDS,
                                  stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise DraftError(f"UI-Automation ({action}) lief nicht ({type(e).__name__}: {e})",
                             window_open=None) from None
        text = done.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff")
        line = text.splitlines()[-1] if text else ""
        try:
            data = json.loads(line)
        except ValueError:
            err = done.stderr.decode("utf-8", "replace").strip()[:300]
            raise DraftError(f"UI-Automation ({action}) gab keine Antwort (Exit {done.returncode}: {err or repr(line)})",
                             window_open=None) from None
        log.info("compose window %s: %s", action, data)
        return WindowAction(done=bool(data.get("done")), windows=int(data.get("windows", 0)),
                            reason=str(data.get("reason", "")))
