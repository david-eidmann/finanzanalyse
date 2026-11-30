"""ArchiveRunLock.holder: who holds the run lock, read-only - a live holder is described, a free or
stale lock gives None, and the look never removes or changes the lock file. Invented data only."""
import os

from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
from documents.intake.test_archive_run_lock import LockFileCase
from support.foreign_process import ForeignProcess


class RunLockHolderTest(LockFileCase):
    def test_free(self):
        self.assertIsNone(ArchiveRunLock.holder(self.data_dir))
        self.assertEqual(list(self.data_dir.root.iterdir()), [])

    def test_live_holder_is_described(self):
        living = ForeignProcess()
        self.addCleanup(living.stop)
        text = self.write_lock(living.pid, command="papierkram dokumente intake")
        holder = ArchiveRunLock.holder(self.data_dir)
        self.assertIn("'papierkram dokumente intake'", holder)
        self.assertIn(f"Prozess {living.pid}", holder)
        self.assertIn("seit 2026-11-29T10:00:00", holder)
        self.assertEqual(self.lock_path.read_text(encoding="utf-8"), text)

    def test_own_process_holding_it_is_live(self):
        with ArchiveRunLock(self.data_dir, command="papierkram dokumente mails"):
            self.assertIn(f"Prozess {os.getpid()}", ArchiveRunLock.holder(self.data_dir))
        self.assertIsNone(ArchiveRunLock.holder(self.data_dir))

    def test_stale_lock_is_none_and_stays_untouched(self):
        text = self.write_lock(ForeignProcess.ended_pid())
        self.assertIsNone(ArchiveRunLock.holder(self.data_dir))
        self.assertEqual(self.lock_path.read_text(encoding="utf-8"), text, "holder must never remove a lock")
        self.assertEqual([p.name for p in self.data_dir.root.iterdir()], [ArchiveRunLock.NAME])

    def test_other_machine_and_unreadable_count_as_live(self):
        text = self.write_lock(ForeignProcess.ended_pid(), host="anderer-rechner-erfunden")
        self.assertIn("auf anderer-rechner-erfunden", ArchiveRunLock.holder(self.data_dir))
        self.assertEqual(self.lock_path.read_text(encoding="utf-8"), text)
        self.lock_path.write_text("{kaputt", encoding="utf-8")
        self.assertIn("nicht lesbar", ArchiveRunLock.holder(self.data_dir))
        self.assertEqual(self.lock_path.read_text(encoding="utf-8"), "{kaputt")
