"""ThunderbirdInstall: thunderbird.exe from the profile's compatibility.ini. Invented profiles only."""
import unittest

from papierkram.mail.mail_error import MailError
from papierkram.mail.thunderbird_install import ThunderbirdInstall
from papierkram.mail.thunderbird_profile import ThunderbirdProfile
from support.scratch_dirs import TempDirTestCase


class ThunderbirdInstallTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        (self.tmp / "profil").mkdir()
        self.profile = ThunderbirdProfile(self.tmp / "profil")
        self.program = self.tmp / "Programm" / "Thunderbird"
        self.program.mkdir(parents=True)

    def ini(self, text: str) -> None:
        (self.profile.path / "compatibility.ini").write_text(text, encoding="utf-8")

    def test_last_app_dir(self):
        (self.program / "thunderbird.exe").write_bytes(b"invented")
        self.ini(f"[Compatibility]\nLastVersion=161.0\nLastAppDir={self.program}\nLastPlatformDir=C:\\nirgends\n")
        self.assertEqual(ThunderbirdInstall(self.profile).executable(), self.program / "thunderbird.exe")

    def test_falls_back_to_last_platform_dir(self):
        (self.program / "thunderbird.exe").write_bytes(b"invented")
        self.ini(f"[Compatibility]\nLastAppDir={self.tmp / 'weg'}\nLastPlatformDir={self.program}\n")
        self.assertEqual(ThunderbirdInstall(self.profile).executable(), self.program / "thunderbird.exe")

    def test_errors_name_what_is_missing(self):
        with self.assertRaisesRegex(MailError, "compatibility.ini fehlt"):
            ThunderbirdInstall(self.profile).executable()
        self.ini(f"[Compatibility]\nLastAppDir={self.program}\n")
        with self.assertRaisesRegex(MailError, "geprüft: .*thunderbird.exe"):
            ThunderbirdInstall(self.profile).executable()
        self.ini("[Compatibility]\nLastVersion=161.0\n")
        with self.assertRaisesRegex(MailError, "LastAppDir fehlt"):
            ThunderbirdInstall(self.profile).executable()


if __name__ == "__main__":
    unittest.main()
