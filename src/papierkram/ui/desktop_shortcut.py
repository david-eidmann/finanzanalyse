"""'papierkram ui --verknuepfung': Unterlagen.lnk on the desktop (or in a given folder) that starts the launcher
unterlagen.cmd in the repo root. Windows only, one PowerShell call through the WScript.Shell COM object (standard
on Windows, no dependency); the desktop is [Environment]::GetFolderPath('Desktop') unless a folder is given.
Like every file of the program the link is written as temp_Unterlagen.lnk and then renamed onto its name.

The script goes in as -EncodedCommand (no quoting of paths on the command line); inside it, paths are
single-quoted PowerShell literals. The runner is injectable: tests never touch the real desktop."""
from __future__ import annotations

import base64
import logging
import subprocess
import sys
from pathlib import Path
from typing import Callable

from ..core.atomic_writer import AtomicWriter
from ..core.data_dir import DataDir
from .ui_error import UiError

log = logging.getLogger("papierkram.ui.shortcut")

Runner = Callable[[list[str]], subprocess.CompletedProcess]


class DesktopShortcut:
    LINK_NAME = "Unterlagen.lnk"
    LAUNCHER_NAME = "unterlagen.cmd"
    DESCRIPTION = "Unterlagen im Browser ansehen (papierkram ui)"
    TIMEOUT_SECONDS = 60

    def __init__(self, runner: Runner | None = None, launcher: Path | None = None, platform: str = sys.platform):
        self.runner = runner or self._run_powershell
        self.launcher = Path(launcher) if launcher else DataDir.repo_root() / self.LAUNCHER_NAME
        self.platform = platform

    def create(self, folder: Path | None = None) -> Path:
        """the path of the link; folder None = the desktop"""
        if self.platform != "win32":
            raise UiError("Gunnar, die Verknüpfung gibt es nur unter Windows.")
        if not self.launcher.is_file():
            raise UiError(f"Der Starter {self.launcher} fehlt - ohne ihn keine Verknüpfung.")
        if folder is not None:
            folder = Path(folder).expanduser().resolve()
            if not folder.is_dir():
                raise UiError(f"Den Ordner {folder} gibt es nicht - die Verknüpfung wurde nicht angelegt.")
        result = self.runner(self.command(folder))
        if result.returncode != 0:
            detail = " ".join((result.stderr or result.stdout or "").split())[:300]
            raise UiError(f"Verknüpfung nicht angelegt (PowerShell, Code {result.returncode}): {detail}")
        link = Path((result.stdout or "").strip())
        if link.name != self.LINK_NAME or not link.is_file():
            raise UiError(f"Verknüpfung nicht angelegt: PowerShell meldet {str(link)[:200]!r}.")
        log.info("shortcut written: %s -> %s", link, self.launcher)
        return link

    def command(self, folder: Path | None) -> list[str]:
        encoded = base64.b64encode(self.script(folder).encode("utf-16-le")).decode("ascii")
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-EncodedCommand", encoded]

    def script(self, folder: Path | None) -> str:
        where = (self._literal(str(folder)) if folder is not None
                 else "[Environment]::GetFolderPath('Desktop')")
        temp_name = AtomicWriter.PREFIX + self.LINK_NAME
        return "\n".join([
            "$ErrorActionPreference = 'Stop'",
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
            f"$folder = {where}",
            "if (-not $folder -or -not (Test-Path -LiteralPath $folder -PathType Container)) "
            "{ throw 'Desktop-Ordner nicht gefunden' }",
            f"$final = Join-Path $folder {self._literal(self.LINK_NAME)}",
            f"$temp = Join-Path $folder {self._literal(temp_name)}",
            "$shell = New-Object -ComObject WScript.Shell",
            "$link = $shell.CreateShortcut($temp)",
            f"$link.TargetPath = {self._literal(str(self.launcher))}",
            f"$link.WorkingDirectory = {self._literal(str(self.launcher.parent))}",
            f"$link.Description = {self._literal(self.DESCRIPTION)}",
            "$link.Save()",
            "Move-Item -LiteralPath $temp -Destination $final -Force",
            "[Console]::Out.Write($final)",
        ])

    @staticmethod
    def _literal(text: str) -> str:
        """a single-quoted PowerShell string: nothing inside is expanded, a quote is doubled (PowerShell also
        takes the typographic single quotes as quotes)"""
        for quote in "'‘’‚‛":
            text = text.replace(quote, quote * 2)
        return "'" + text + "'"

    def _run_powershell(self, args: list[str]) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=self.TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise UiError(f"Verknüpfung nicht angelegt: PowerShell lässt sich nicht starten ({e}).") from None
