"""The drafts book is part of the encrypted cloud backup (mirrored tree 'mail_entwuerfe') and comes back with
--mail-entwuerfe. Only invented addresses and texts."""
import argparse
import datetime
import unittest

from papierkram.backup.backup_restorer import BackupRestorer
from papierkram.backup.backup_service import BackupService
from papierkram.backup.commands.backup_restore_command import BackupRestoreCommand
from papierkram.backup.mirrored_tree import MirroredTree
from papierkram.core.atomic_writer import AtomicWriter
from papierkram.core.data_dir import DataDir
from papierkram.mail.drafts.draft_book import DraftBook
from papierkram.mail.drafts.draft_entry import DraftEntry
from papierkram.mail.drafts.draft_paths import DraftPaths
from support.backup_fixture import BackupFixture

DAY = datetime.date(2026, 12, 1)


class DraftBackupTest(BackupFixture):
    def entry(self, nr: int) -> DraftEntry:
        return DraftEntry(nr=nr, created="2026-11-30T10:00:00", account="imap.example.de",
                          sender="erika.muster@example.de", to=("service@versicherung-beispiel.example",),
                          subject=f"Vertrag 4711 Nr. {nr}", attachments=(), input_sha256="a" * 64,
                          text_sha256="a" * 64, mail_id=nr, message_key=f"draft{nr}@example.de",
                          drafts_folder="Drafts", sent_folder="Sent")

    def write_draft(self, nr: int) -> None:
        paths = DraftPaths(self.data_dir)
        text = f"Sehr geehrte Damen und Herren, bitte prüfen Sie Nr. {nr}.\n"
        AtomicWriter(paths.input_file(nr)).write_text(text)
        AtomicWriter(paths.draft_file(nr)).write_text(text + "-- \nErika Muster\n")    # with a signature
        DraftBook(paths.book_file).add(self.entry(nr))

    def test_drafts_book_is_mirrored_and_restored(self):
        self.write_draft(1)
        tree = next(t for t in MirroredTree.for_data_dir(self.data_dir) if t.name == "mail_entwuerfe")
        self.assertEqual(sorted(tree.files()), ["buch.json", "texte/0001_eingabe.txt", "texte/0001_entwurf.txt"])
        result = self.service.run(DAY)
        self.assertEqual(result.targets[1].uploaded["mail_entwuerfe"], 3)
        self.assertTrue((self.cloud / "mail_entwuerfe_manifest.json.age").is_file())
        self.assertNotIn(b"Vertrag", b"".join(p.read_bytes() for p in (self.cloud / "mail_entwuerfe").iterdir()))

        self.write_draft(2)
        self.assertEqual(self.service.run(DAY).targets[1].uploaded["mail_entwuerfe"], 3,
                         "the changed book and the two new texts go up")

        fresh = DataDir(self.tmp / "neuer_rechner" / "daten")
        report = BackupRestorer(BackupService(fresh, self.config, self.keys)).restore("cloud", day=DAY,
                                                                                      trees=["mail_entwuerfe"])
        self.assertTrue(report.ok, report.problems)
        back = DraftBook(DraftPaths(fresh).book_file)
        self.assertEqual([e.nr for e in back.entries()], [1, 2])
        self.assertEqual(back.next_nr, 3)
        self.assertTrue(DraftPaths(fresh).draft_file(2).is_file())

    def test_restore_switch_selects_the_tree(self):
        parser = argparse.ArgumentParser()
        BackupRestoreCommand().configure(parser)
        args = parser.parse_args(["--source", "cloud", "--mail-entwuerfe"])
        chosen = [t.name for t in MirroredTree.for_data_dir(self.data_dir) if getattr(args, t.name)]
        self.assertEqual(chosen, ["mail_entwuerfe"])


if __name__ == "__main__":
    unittest.main()
