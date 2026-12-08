"""ThunderbirdAccounts: accounts, sender and drafts/sent folders from prefs.js, as 'mail entwurf' uses them.
Invented profiles only."""
import unittest

from papierkram.mail.mail_error import MailError
from papierkram.mail.thunderbird_accounts import ThunderbirdAccounts
from papierkram.mail.thunderbird_profile import ThunderbirdProfile
from support.scratch_dirs import TempDirTestCase

PREFS = r'''// Mozilla User Preferences
user_pref("mail.account.account1.identities", "id1,id3");
user_pref("mail.account.account1.server", "server1");
user_pref("mail.account.account2.identities", "id2");
user_pref("mail.account.account2.server", "server2");
user_pref("mail.account.account3.server", "server3");
user_pref("mail.account.account4.identities", "id4");
user_pref("mail.account.account4.server", "server4");
user_pref("mail.identity.id1.useremail", "erika.muster@example.de");
user_pref("mail.identity.id1.draft_folder", "imap://erika.muster%40example.de@imap.example.de/INBOX/Entw%C3%BCrfe");
user_pref("mail.identity.id1.fcc_folder", "imap://erika.muster%40example.de@imap.example.de/Sent%20Items");
user_pref("mail.identity.id3.useremail", "zweite@example.de");
user_pref("mail.identity.id2.useremail", "erika@mail-beispiel.example");
user_pref("mail.identity.id4.useremail", "");
user_pref("mail.server.server1.directory-rel", "[ProfD]ImapMail/imap.example.de");
user_pref("mail.server.server2.directory", "C:\\Users\\erika\\Profil\\ImapMail\\imap.mail-beispiel.example");
user_pref("mail.server.server3.directory-rel", "[ProfD]Mail/Local Folders");
user_pref("mail.server.server4.directory-rel", "[ProfD]ImapMail/imap.ohne-absender.example");
user_pref("mail.compose.max_recycled_windows", 0);
'''


class ThunderbirdAccountsTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        (self.tmp / "profil").mkdir()
        self.profile = ThunderbirdProfile(self.tmp / "profil")

    def accounts(self, prefs: str = PREFS) -> ThunderbirdAccounts:
        (self.profile.path / "prefs.js").write_text(prefs, encoding="utf-8")
        return ThunderbirdAccounts(self.profile)

    def test_accounts_with_sender_and_decoded_folders(self):
        found = {a.account: a for a in self.accounts().all()}
        self.assertEqual(sorted(found), ["imap.example.de", "imap.mail-beispiel.example"])  # no identity/sender: left out
        first = found["imap.example.de"]
        self.assertEqual((first.address, first.drafts_folder, first.sent_folder),
                         ("erika.muster@example.de", "INBOX/Entwürfe", "Sent Items"))     # first identity counts
        second = found["imap.mail-beispiel.example"]
        self.assertEqual((second.drafts_folder, second.sent_folder), ("Drafts", "Sent"))  # Thunderbird's defaults

    def test_find_exact_part_ambiguous_missing(self):
        accounts = self.accounts()
        self.assertEqual(accounts.find("IMAP.example.de").account, "imap.example.de")
        self.assertEqual(accounts.find("mail-beispiel").account, "imap.mail-beispiel.example")
        with self.assertRaisesRegex(MailError, "mehrdeutig"):
            accounts.find("example")
        with self.assertRaisesRegex(MailError, "'nirgends' gibt es im Thunderbird-Profil nicht"):
            accounts.find("nirgends")

    def test_exact_name_wins_over_a_longer_match(self):
        prefs = PREFS.replace("ImapMail/imap.example.de", "ImapMail/example.de") \
            .replace("imap.ohne-absender.example", "example.de.alt").replace('"id4.useremail", ""',
                                                                              '"id4.useremail", "alt@example.de"')
        self.assertEqual(self.accounts(prefs).find("example.de").address, "erika.muster@example.de")

    def test_without_prefs(self):
        with self.assertRaisesRegex(MailError, "prefs.js fehlt"):
            ThunderbirdAccounts(self.profile).all()

    def test_folder_of(self):
        self.assertEqual(ThunderbirdAccounts.folder_of("mailbox://nobody@Local%20Folders/Unsent%20Messages"),
                         "Unsent Messages")
        self.assertEqual(ThunderbirdAccounts.folder_of("imap://u%40h@h/INBOX/Drafts"), "INBOX/Drafts")
        for unusable in (None, "", "Drafts", 7):
            self.assertEqual(ThunderbirdAccounts.folder_of(unusable), "")


if __name__ == "__main__":
    unittest.main()
