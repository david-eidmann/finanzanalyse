import unittest

from finanzanalyse.mail.mail_error import MailError
from finanzanalyse.mail.thunderbird_profile import ThunderbirdProfile
from mail.mail_fixtures import FakeProfile, make_message
from support.scratch_dirs import TempDirTestCase


class ThunderbirdProfileTest(TempDirTestCase):
    def appdata(self, ini: str):
        base = self.tmp / "appdata"
        for sub in ("Profiles/abc.default-release", "Profiles/old.default"):
            (base / "Thunderbird" / sub).mkdir(parents=True)
        (base / "Thunderbird" / "profiles.ini").write_text(ini, encoding="utf-8")
        return base

    def test_install_default_wins_over_profile_default(self):
        base = self.appdata("[Profile1]\nName=old\nIsRelative=1\nPath=Profiles/old.default\nDefault=1\n\n"
                            "[Install4F96D1932A9F858E]\nDefault=Profiles/abc.default-release\nLocked=1\n\n"
                            "[General]\nVersion=2\n")
        profile = ThunderbirdProfile.locate(appdata=base)
        self.assertEqual(profile.path, base / "Thunderbird" / "Profiles" / "abc.default-release")

    def test_profile_with_default_flag_without_install_section(self):
        base = self.appdata("[Profile0]\nName=a\nIsRelative=1\nPath=Profiles/abc.default-release\n\n"
                            "[Profile1]\nName=old\nIsRelative=1\nPath=Profiles/old.default\nDefault=1\n")
        self.assertEqual(ThunderbirdProfile.locate(appdata=base).path.name, "old.default")

    def test_errors(self):
        with self.assertRaises(MailError):
            ThunderbirdProfile.locate(appdata=self.tmp / "nowhere")
        base = self.appdata("[Profile0]\nPath=Profiles/abc.default-release\n[Profile1]\nPath=Profiles/old.default\n")
        with self.assertRaises(MailError):
            ThunderbirdProfile.locate(appdata=base)   # two profiles, none marked default
        with self.assertRaises(MailError):
            ThunderbirdProfile(self.tmp / "gibtsnicht")

    def test_configured_path_wins(self):
        fake = FakeProfile(self.tmp)
        self.assertEqual(ThunderbirdProfile.locate(fake.path, appdata=self.tmp / "nowhere").path, fake.path)

    def test_mailbox_files(self):
        fake = FakeProfile(self.tmp)
        (fake.account_dir / "msgFilterRules.dat").write_bytes(b"")
        (fake.account_dir / "msgFilterRules").write_bytes(b"")
        boxes = ThunderbirdProfile(fake.path).mailbox_files()
        self.assertEqual([b.key for b in boxes],
                         ["imap.example.de/INBOX", "imap.example.de/INBOX/Rechnungen", "imap.example.de/Sent"])
        self.assertEqual(boxes[1].path, fake.rechnungen)
        self.assertEqual({b.account for b in boxes}, {"imap.example.de"})

    def test_profile_is_never_written(self):
        fake = FakeProfile(self.tmp)
        fake.write(fake.inbox, make_message("a@example.com", "x"))
        before = fake.snapshot()
        ThunderbirdProfile(fake.path).mailbox_files()
        self.assertEqual(fake.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
