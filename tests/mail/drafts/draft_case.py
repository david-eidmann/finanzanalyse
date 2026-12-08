"""Test base for 'mail entwurf': an initialised data dir, a fake Thunderbird profile with one account (prefs.js with
identity and drafts/sent folders, compatibility.ini pointing at an invented thunderbird.exe) and a fake Thunderbird
that 'saves' a compose window by appending a draft to the Drafts mbox. No real Thunderbird, no window, no
PowerShell: ThunderbirdLauncher.open_compose and ComposeWindow.count/save/close are replaced, the waits are
instant. Only invented addresses and texts."""
import datetime as dt
import email.utils
import io
import sys
from pathlib import Path
from unittest import mock

from papierkram.cli.main import Cli
from papierkram.cli.output import Output
from papierkram.mail.drafts.compose_window import ComposeWindow
from papierkram.mail.drafts.draft_tools import DraftTools
from papierkram.mail.drafts.thunderbird_launcher import ThunderbirdLauncher
from papierkram.mail.drafts.window_action import WindowAction
from mail.mail_fixtures import FakeProfile, make_message
from support.fake_keyring import FakeKeyring
from support.scratch_dirs import TempDirTestCase

SENDER = "erika.muster@example.de"
RECIPIENT = "service@versicherung-beispiel.example"


class FakeThunderbird:
    """the compose windows Thunderbird would show, and what 'save' writes into the Drafts mbox"""

    def __init__(self, case: "DraftCase"):
        self.case = case
        self.arguments = []          # every ComposeArgument handed to open_compose
        self.open_windows: list[str] = []
        self.opens_window = True
        self.save_works = True       # the save button can be pressed
        self.save_writes = True      # ... and a draft lands in the mbox
        self.copies_per_save = 1     # Thunderbird sometimes leaves two
        self.close_works = True
        self.signature = ""          # appended to the saved body, as an identity signature would be
        self.saved = 0

    def open_compose(self, argument) -> None:
        self.arguments.append(argument)
        if self.opens_window:
            self.open_windows.append(argument.subject)

    def count(self, subject: str) -> int:
        return self.open_windows.count(subject)

    def save(self, subject: str) -> WindowAction:
        if not self.save_works:
            return WindowAction(False, 1, "no-save-button")
        if self.save_writes:
            argument = [a for a in self.arguments if a.subject == subject][-1]
            body = argument.message.read_text(encoding="utf-8") + self.signature
            self.saved += 1
            draft = self.case.message(f"draft{self.saved}@example.de", subject, body, to=", ".join(argument.to))
            self.case.profile.append(self.case.drafts_mbox, *([draft] * self.copies_per_save))
        return WindowAction(True, 1)

    def close(self, subject: str) -> WindowAction:
        if not self.close_works:
            return WindowAction(False, 1, "still-open")
        self.open_windows.remove(subject)
        return WindowAction(True, 0)


class DraftCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.profile = FakeProfile(self.tmp)
        self.drafts_mbox = self.profile.account_dir / "Drafts"
        self.drafts_mbox.write_bytes(b"")
        prefs = self.profile.path / "prefs.js"
        prefs.write_text(prefs.read_text(encoding="utf-8") + "\n".join([
            'user_pref("mail.account.account1.identities", "id1");',
            'user_pref("mail.account.account1.server", "server2");',
            f'user_pref("mail.identity.id1.useremail", "{SENDER}");',
            'user_pref("mail.identity.id1.draft_folder", "imap://erika.muster%40example.de@imap.example.de/Drafts");',
            'user_pref("mail.identity.id1.fcc_folder", "imap://erika.muster%40example.de@imap.example.de/Sent");',
        ]) + "\n", encoding="utf-8")
        program = self.tmp / "Thunderbird"
        program.mkdir()
        (program / "thunderbird.exe").write_bytes(b"invented")
        (self.profile.path / "compatibility.ini").write_text(
            f"[Compatibility]\nLastVersion=161.0\nLastAppDir={program}\nLastPlatformDir={program}\n", encoding="utf-8")

        self.data = self.tmp / "daten"
        self.keyring = FakeKeyring()
        code, out, err = self.cli("init")
        self.assertEqual(code, 0, out + err)
        settings = self.data / "settings.toml"
        toml_path = str(self.profile.path).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[mail]\nthunderbird_profile = "{toml_path}"\n'.encode())

        self.thunderbird = FakeThunderbird(self)
        fake = self.thunderbird
        for target, name, new in (
                (ThunderbirdLauncher, "open_compose", lambda launcher, argument: fake.open_compose(argument)),
                (ComposeWindow, "count", lambda window: fake.count(window.subject)),
                (ComposeWindow, "save", lambda window: fake.save(window.subject)),
                (ComposeWindow, "close", lambda window: fake.close(window.subject)),
                (DraftTools, "sleep", staticmethod(lambda seconds: None))):
            patcher = mock.patch.object(target, name, new)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.text_file = self.tmp / "brief.txt"
        self.text_file.write_text("Sehr geehrte Damen und Herren,\n\nbitte prüfen Sie meinen Vertrag. Die Police "
                                  "liegt bei.\n\nMit freundlichen Grüßen\nErika Muster\n", encoding="utf-8")

    @staticmethod
    def message(message_id: str, subject: str, body: str, to: str = RECIPIENT, status: str = "0001",
                when: dt.datetime | None = None) -> bytes:
        when = (when or dt.datetime.now()).astimezone()
        return make_message(message_id, subject, sender=f"Erika Muster <{SENDER}>", to=to,
                            body=body.replace("\r\n", "\n").replace("\n", "\r\n"), status=status,
                            date=email.utils.format_datetime(when))

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        cli = Cli(Output(out, err), key_backend=self.keyring)
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            code = cli.run(["--data-dir", str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()

    def save(self, subject: str = "Vertrag 4711 prüfen", *extra, text: Path | None = None):
        return self.cli("mail", "entwurf", "speichern", "--konto", "example", "--an", RECIPIENT, "--betreff", subject,
                        "--text", str(text or self.text_file), *extra)

    @property
    def drafts_root(self) -> Path:
        return self.data / "mail_entwuerfe"
