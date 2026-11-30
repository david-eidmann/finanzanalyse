"""IndexState at the start of 'papierkram ui': refreshed like every reading command, not refreshed while an archive
run holds the run lock, not refreshed (but started) when another command holds the database."""
import datetime as dt
import sqlite3
import unittest
from unittest import mock

from documents.archive.archive_case import ArchiveCase
from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
from papierkram.ui import index_state
from papierkram.ui.index_state import IndexState

NOW = dt.datetime(2026, 11, 29, 10, 15, 30, 123456)


class IndexStateTest(ArchiveCase):
    def test_refresh_picks_up_documents_and_keeps_the_problems(self):
        doc = self.put(b"erfunden fuer den Index", name="Scan.pdf")
        broken = self.put(b"erfunden, Begleitdatei kaputt", slug="kaputt", name="Kaputt.pdf")
        broken.sidecar_path.write_text("kein Kopf", encoding="utf-8")
        (self.data / "dokumente" / "2026" / "irgendwas.pdf").write_bytes(b"ohne Schema")
        state = IndexState.at_start(self.ctx, holder=lambda data_dir: None, now=lambda: NOW)
        self.assertEqual(state.refreshed_at, dt.datetime(2026, 11, 29, 10, 15, 30))
        self.assertIsNone(state.note)
        self.assertIsNone(state.run_holder)
        kinds = sorted(p.kind for p in state.problems)
        self.assertIn("begleitdatei", kinds)
        self.assertIn("name", kinds)
        self.assertEqual(state.hidden, 2)
        self.assertIsNotNone(self.repo.find_sha(doc.sha256))
        self.assertEqual(state.summary_dict(), {"aufgefrischt": "2026-11-29T10:15:30", "hinweis": None,
                                                "archivlauf": None, "probleme": len(kinds), "versteckt": 2})

    def test_no_refresh_while_an_archive_run_holds_the_lock(self):
        self.put(b"erfunden, noch nicht im Index", name="Scan.pdf")
        with ArchiveRunLock(self.ctx.data_dir, "papierkram dokumente intake"):
            with mock.patch.object(index_state, "ArchiveSession") as session:
                state = IndexState.at_start(self.ctx)
        session.assert_not_called()
        self.assertIsNone(state.refreshed_at)
        self.assertIn("papierkram dokumente intake", state.run_holder)
        self.assertIn("Archivlauf", state.note)
        self.assertEqual(state.summary_dict()["archivlauf"], state.run_holder)
        self.assertEqual(self.repo.all(), [])

    def test_a_stale_lock_does_not_stop_the_refresh(self):
        holder = mock.Mock(return_value=None)
        state = IndexState.at_start(self.ctx, holder=holder)
        holder.assert_called_once_with(self.ctx.data_dir)
        self.assertIsNotNone(state.refreshed_at)

    def test_database_held_by_another_command(self):
        with mock.patch.object(index_state, "ArchiveSession",
                               side_effect=sqlite3.OperationalError("database is locked")):
            with self.assertLogs("papierkram.ui", "WARNING"):
                state = IndexState.at_start(self.ctx, holder=lambda data_dir: None)
        self.assertIsNone(state.refreshed_at)
        self.assertIn("belegt", state.note)

    def test_other_database_errors_are_not_swallowed(self):
        with mock.patch.object(index_state, "ArchiveSession", side_effect=sqlite3.OperationalError("no such table")):
            with self.assertRaises(sqlite3.OperationalError):
                IndexState.at_start(self.ctx, holder=lambda data_dir: None)


if __name__ == "__main__":
    unittest.main()
