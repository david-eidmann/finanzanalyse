"""ComposeWindow with subprocess.run replaced: base64 arguments, the JSON answer, failures. The PowerShell script
itself is never run - only parsed (test_script_parses)."""
import base64
import os
import subprocess
import unittest
from unittest import mock

from papierkram.mail.drafts.compose_window import ComposeWindow
from papierkram.mail.drafts.draft_error import DraftError
from papierkram.mail.drafts.window_action import WindowAction

SUBJECT = "-Vertrag 4711, „bitte“ prüfen 'jetzt'"


class ComposeWindowTest(unittest.TestCase):
    def answer(self, stdout: bytes = b"", stderr: bytes = b"", code: int = 0):
        self.calls = []

        def run(command, **kwargs):
            self.calls.append((command, kwargs))
            return subprocess.CompletedProcess(command, code, stdout, stderr)
        patcher = mock.patch("papierkram.mail.drafts.compose_window.subprocess.run", run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_command_passes_texts_as_base64_and_never_in_code(self):
        command = ComposeWindow(SUBJECT).command("save")
        self.assertEqual(command[0].lower(), str(ComposeWindow.powershell()).lower())
        self.assertTrue(command[0].lower().endswith(r"windowspowershell\v1.0\powershell.exe"))
        self.assertEqual(command[command.index("-File") + 1], str(ComposeWindow.SCRIPT))
        self.assertEqual(command[command.index("-Action") + 1], "save")
        subject = command[command.index("-SubjectBase64") + 1]
        prefix = command[command.index("-PrefixBase64") + 1]
        self.assertEqual(base64.b64decode(subject).decode("utf-8"), SUBJECT)
        self.assertEqual(base64.b64decode(prefix).decode("utf-8"), "Write: ")
        self.assertFalse(any(SUBJECT in part for part in command))
        self.assertTrue(all(part.isascii() for part in command[1:] if part != str(ComposeWindow.SCRIPT)))

    def test_json_answer_becomes_a_window_action(self):
        self.answer(b'\xef\xbb\xbf{"done":true,"windows":1,"reason":""}\r\n')
        self.assertEqual(ComposeWindow(SUBJECT).save(), WindowAction(True, 1, ""))
        command, kwargs = self.calls[0]
        self.assertEqual(command[command.index("-Action") + 1], "save")
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["timeout"], ComposeWindow.TIMEOUT_SECONDS)

    def test_last_line_counts(self):
        self.answer(b'Warnung vorher\r\n{"done":false,"windows":1,"reason":"still-open"}\r\n')
        self.assertEqual(ComposeWindow(SUBJECT).close(), WindowAction(False, 1, "still-open"))

    def test_count(self):
        self.answer(b'{"done":true,"windows":2,"reason":""}')
        self.assertEqual(ComposeWindow(SUBJECT).count(), 2)

    def test_count_that_failed_cannot_tell_about_windows(self):
        self.answer(b'{"done":false,"windows":-1,"reason":"error: COMException: kaputt"}')
        with self.assertRaises(DraftError) as caught:
            ComposeWindow(SUBJECT).count()
        self.assertIn("konnte die Fenster nicht zählen (error: COMException: kaputt)", str(caught.exception))
        self.assertIsNone(caught.exception.window_open)

    def test_no_json_names_exit_code_and_stderr(self):
        self.answer(b"", "Fehler im Skript: ü".encode("utf-8"), code=1)
        with self.assertRaises(DraftError) as caught:
            ComposeWindow(SUBJECT).save()
        self.assertIn("gab keine Antwort (Exit 1: Fehler im Skript: ü)", str(caught.exception))
        self.assertIsNone(caught.exception.window_open)

    def test_powershell_missing_or_hanging(self):
        for error in (FileNotFoundError("powershell.exe"), subprocess.TimeoutExpired("powershell.exe", 60)):
            with self.subTest(error=type(error).__name__):
                with mock.patch("papierkram.mail.drafts.compose_window.subprocess.run", side_effect=error):
                    with self.assertRaisesRegex(DraftError, f"lief nicht \\({type(error).__name__}"):
                        ComposeWindow(SUBJECT).close()


class ComposeWindowScriptTest(unittest.TestCase):
    def test_script_is_ascii(self):
        self.assertTrue(ComposeWindow.SCRIPT.read_bytes().isascii())

    @unittest.skipUnless(ComposeWindow.powershell().is_file(), "Windows PowerShell fehlt")
    def test_script_parses(self):
        """only the parser - the script is never executed"""
        check = ("$errors = $null; $tokens = $null; "
                 "[void][System.Management.Automation.Language.Parser]::ParseFile($env:PAPIERKRAM_PS1, [ref]$tokens, "
                 "[ref]$errors); [Console]::Out.WriteLine($errors.Count)")
        done = subprocess.run([str(ComposeWindow.powershell()), "-NoProfile", "-NonInteractive", "-Command", check],
                              capture_output=True, timeout=120, stdin=subprocess.DEVNULL,
                              env={**os.environ, "PAPIERKRAM_PS1": str(ComposeWindow.SCRIPT)})
        self.assertEqual(done.stdout.decode("ascii", "replace").strip(), "0", done.stderr.decode("utf-8", "replace"))


if __name__ == "__main__":
    unittest.main()
