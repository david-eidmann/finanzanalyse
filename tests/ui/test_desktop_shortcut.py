"""DesktopShortcut: the PowerShell script it builds (fake runner, temp folders only - never the real desktop),
its errors, and on Windows one real run into a temporary folder."""
import base64
import shutil
import subprocess
import sys
import unittest

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.ui.desktop_shortcut import DesktopShortcut
from finanzanalyse.ui.ui_error import UiError
from support.scratch_dirs import TempDirTestCase


def decoded(args) -> str:
    return base64.b64decode(args[args.index("-EncodedCommand") + 1]).decode("utf-16-le")


class DesktopShortcutTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.launcher = self.tmp / "repo" / "unterlagen.cmd"
        self.launcher.parent.mkdir()
        self.launcher.write_text("@echo off\r\n", encoding="ascii")
        self.folder = self.tmp / "Ordner mit 'Quote' und ä"
        self.folder.mkdir()
        self.calls = []

    def fake(self, returncode=0, write=True, stdout=None, stderr=""):
        def runner(args):
            self.calls.append(args)
            link = self.folder / DesktopShortcut.LINK_NAME
            if write:
                link.write_bytes(b"erfundene Verknuepfung")
            return subprocess.CompletedProcess(args, returncode, stdout=str(link) if stdout is None else stdout,
                                               stderr=stderr)
        return runner

    def shortcut(self, runner, **kw) -> DesktopShortcut:
        return DesktopShortcut(runner=runner, launcher=self.launcher, platform=kw.get("platform", "win32"))

    def test_into_a_folder(self):
        link = self.shortcut(self.fake()).create(self.folder)
        self.assertEqual(link, self.folder / "Unterlagen.lnk")
        args = self.calls[0]
        self.assertEqual(args[0], "powershell.exe")
        self.assertIn("-NoProfile", args)
        script = decoded(args)
        self.assertIn("$folder = '" + str(self.folder).replace("'", "''") + "'", script)
        self.assertIn("$link.TargetPath = '" + str(self.launcher) + "'", script)
        self.assertIn("$link.WorkingDirectory = '" + str(self.launcher.parent) + "'", script)
        self.assertIn("'temp_Unterlagen.lnk'", script)
        self.assertIn("Move-Item -LiteralPath $temp -Destination $final -Force", script)
        self.assertNotIn("GetFolderPath", script)

    def test_desktop_by_default(self):
        script = self.shortcut(self.fake()).script(None)
        self.assertIn("$folder = [Environment]::GetFolderPath('Desktop')", script)

    def test_quotes_cannot_break_out_of_the_literal(self):
        literal = DesktopShortcut._literal("a'b’c; Remove-Item x")
        self.assertEqual(literal, "'a''b’’c; Remove-Item x'")

    def test_errors(self):
        with self.assertRaisesRegex(UiError, "nur unter Windows"):
            self.shortcut(self.fake(), platform="linux").create(self.folder)
        with self.assertRaisesRegex(UiError, r"Code 1\): Zugriff verweigert"):
            self.shortcut(self.fake(returncode=1, write=False, stderr="Zugriff\r\n verweigert")).create(self.folder)
        with self.assertRaisesRegex(UiError, "nicht angelegt"):
            self.shortcut(self.fake(write=False)).create(self.folder)
        with self.assertRaisesRegex(UiError, "nicht angelegt"):
            self.shortcut(self.fake(stdout=str(self.launcher))).create(self.folder)
        with self.assertRaisesRegex(UiError, "gibt es nicht"):
            self.shortcut(self.fake()).create(self.tmp / "fehlt")
        self.launcher.unlink()
        with self.assertRaisesRegex(UiError, "Starter"):
            self.shortcut(self.fake()).create(self.folder)

    def test_default_launcher_is_the_one_in_the_repo_root(self):
        shortcut = DesktopShortcut(runner=self.fake())
        self.assertEqual(shortcut.launcher, DataDir.repo_root() / "unterlagen.cmd")
        self.assertTrue(shortcut.launcher.is_file())

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell.exe"), "nur unter Windows")
    def test_real_powershell_into_a_temp_folder(self):
        link = DesktopShortcut(launcher=self.launcher).create(self.folder)
        self.assertEqual(link, self.folder / "Unterlagen.lnk")
        self.assertTrue(link.is_file())
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["Unterlagen.lnk"])
        # again: the existing link is replaced
        self.assertEqual(DesktopShortcut(launcher=self.launcher).create(self.folder), link)


class LauncherTest(unittest.TestCase):
    def test_launcher_starts_finanz_ui_from_the_repo(self):
        text = (DataDir.repo_root() / "unterlagen.cmd").read_bytes()
        self.assertTrue(text.isascii())
        self.assertNotIn(b"\n", text.replace(b"\r\n", b""), "cmd files need CRLF")
        self.assertIn(b'cd /d "%~dp0"', text)
        self.assertIn(b'".venv\\Scripts\\finanz.exe" ui', text)
        self.assertIn(b"if errorlevel 1 pause", text)


if __name__ == "__main__":
    unittest.main()
