"""Review M8: two archive-writing runs must not run at once (ArchiveRunLock), a stale lock of a
crashed run is recognised, and the probe never harms the process it looks at (ProcessProbe).
Invented data and the test's own child processes only."""
import json
import os
import socket
import textwrap
from pathlib import Path
from unittest import mock

from papierkram.core.data_dir import DataDir
from papierkram.documents.intake.archive_run_busy_error import ArchiveRunBusyError
from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
from papierkram.documents.intake.process_probe import ProcessProbe
from documents.intake.intake_case import IntakeCase
from support.foreign_process import ForeignProcess
from support.scratch_dirs import TempDirTestCase

SRC = Path(__file__).resolve().parents[3] / "src"


class ProcessProbeTest(TempDirTestCase):
    def test_living_ended_and_own_process(self):
        living = ForeignProcess()
        self.addCleanup(living.stop)
        self.assertTrue(ProcessProbe.alive(os.getpid()))
        self.assertTrue(ProcessProbe.alive(living.pid))
        self.assertTrue(living.running(), "the probe must not end the process it looks at")
        self.assertFalse(ProcessProbe.alive(ForeignProcess.ended_pid()))
        self.assertFalse(ProcessProbe.alive(0))


class LockFileCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.data_dir = DataDir(self.tmp / "daten")
        self.data_dir.root.mkdir()
        self.lock_path = self.data_dir.root / ArchiveRunLock.NAME

    def write_lock(self, pid: int, host: str | None = None, command: str = "papierkram dokumente mails") -> str:
        text = json.dumps({"pid": pid, "host": host or socket.gethostname(), "command": command,
                           "since": "2026-11-29T10:00:00"})
        self.lock_path.write_text(text, encoding="utf-8")
        return text


class ArchiveRunLockTest(LockFileCase):
    def test_taken_and_released(self):
        with ArchiveRunLock(self.data_dir, command="papierkram dokumente intake"):
            holder = json.loads(self.lock_path.read_text(encoding="utf-8"))
            self.assertEqual((holder["pid"], holder["host"], holder["command"]),
                             (os.getpid(), socket.gethostname(), "papierkram dokumente intake"))
        self.assertFalse(self.lock_path.exists())

    def test_reentrant_in_one_process(self):
        with ArchiveRunLock(self.data_dir):
            with ArchiveRunLock(self.data_dir):
                pass
            self.assertTrue(self.lock_path.exists(), "the inner holder must not release the outer one's lock")
        self.assertFalse(self.lock_path.exists())

    def test_a_living_holder_stops_the_second_run_by_name(self):
        living = ForeignProcess()
        self.addCleanup(living.stop)
        text = self.write_lock(living.pid)
        with self.assertRaises(ArchiveRunBusyError) as caught:
            with ArchiveRunLock(self.data_dir):
                self.fail("entered although another run holds the lock")
        self.assertIn("papierkram dokumente mails", str(caught.exception))
        self.assertIn(str(living.pid), str(caught.exception))
        self.assertEqual(self.lock_path.read_text(encoding="utf-8"), text)
        self.assertTrue(living.running())

    def test_stale_lock_of_a_dead_process_is_taken_over(self):
        self.write_lock(ForeignProcess.ended_pid())
        with ArchiveRunLock(self.data_dir):
            self.assertEqual(json.loads(self.lock_path.read_text(encoding="utf-8"))["pid"], os.getpid())
        self.assertEqual(list(self.data_dir.root.iterdir()), [], "nothing of the stale lock left")

    def test_another_machine_or_an_unreadable_lock_is_never_taken(self):
        for text in (self.write_lock(ForeignProcess.ended_pid(), host="anderer-rechner-erfunden"), "{kaputt"):
            self.lock_path.write_text(text, encoding="utf-8")
            with self.assertRaises(ArchiveRunBusyError) as caught:
                with ArchiveRunLock(self.data_dir):
                    pass
            self.assertIn(str(self.lock_path), str(caught.exception))
            self.assertEqual(self.lock_path.read_text(encoding="utf-8"), text)

    def test_a_real_second_process_cannot_take_it(self):
        holder = ForeignProcess(textwrap.dedent(f"""
            import os, sys
            from papierkram.core.data_dir import DataDir
            from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
            with ArchiveRunLock(DataDir({str(self.data_dir.root)!r}), command="papierkram dokumente intake"):
                print(os.getpid(), flush=True)
                sys.stdin.readline()
                os._exit(3)                 # a crash: the lock is not released
            """), env={**os.environ, "PYTHONPATH": str(SRC)})
        self.addCleanup(holder.stop)
        pid = holder.process.stdout.readline().strip()
        self.assertTrue(pid.isdigit(), pid + holder.process.stderr.read() if not pid else pid)
        with self.assertRaises(ArchiveRunBusyError) as caught:
            with ArchiveRunLock(self.data_dir):
                pass
        self.assertIn(f"Prozess {pid}", str(caught.exception))
        holder.finish()
        self.assertEqual(json.loads(self.lock_path.read_text(encoding="utf-8"))["pid"], int(pid))
        with ArchiveRunLock(self.data_dir):  # the crashed run's lock is stale now
            pass
        self.assertFalse(self.lock_path.exists())


class LockedCommandsTest(IntakeCase):
    """the commands: a held lock stops every real run before anything is planned or sent; a dry run
    is not blocked"""
    def setUp(self):
        super().setUp()
        self.living = ForeignProcess()
        self.addCleanup(self.living.stop)
        self.lock_path = self.data / ArchiveRunLock.NAME
        self.lock_path.write_text(json.dumps({"pid": self.living.pid, "host": socket.gethostname(),
                                              "command": "papierkram dokumente mails", "since": "2026-11-29T10:00:00"}),
                                  encoding="utf-8")

    def test_intake_stops_with_the_holders_name(self):
        source = self.drop("rechnung.pdf", self.pdf(self.tmp / "r.pdf", "Erfundene Rechnung 1").read_bytes())
        out, err = self.run_fails("dokumente", "intake")
        self.assertIn("es läuft schon ein Archivlauf: 'papierkram dokumente mails'", out + err)
        self.assertEqual(self.api.requests, [])
        self.assertEqual(self.indexed(), [])
        self.assertTrue(source.exists())
        self.assertTrue(self.lock_path.exists())

    def test_a_dry_run_is_not_blocked(self):
        self.drop("rechnung.pdf", self.pdf(self.tmp / "r.pdf", "Erfundene Rechnung 2").read_bytes())
        code, out, err = self.cli("dokumente", "intake", "--dry-run")
        self.assertNotIn("es läuft schon ein Archivlauf", err)
        self.assertEqual(self.api.requests, [])
        # only the refresh of the list 'nicht aufgenommen' is skipped - and said
        self.assertIn("Liste nicht aufgefrischt (ein anderer Archivlauf läuft)", out)
        self.assertTrue(self.lock_path.exists(), "the other run's lock is untouched")


class SidecarWritingCommandsTest(IntakeCase):
    """'dubletten suchen' (real run), 'dubletten verknuepfen'/'trennen' and 'transkribieren' rewrite sidecars:
    they hold the run lock as the bulk runs do; 'dubletten liste' and 'dubletten suchen --dry-run' take none"""
    def setUp(self):
        super().setUp()
        self.lock_path = self.data / ArchiveRunLock.NAME
        self.put(self.outside / "a.txt", "Erfundene Rechnung Nummer eins mit genug Text fuer einen Abdruck.\n")
        self.run_ok("dokumente", "intake", str(self.outside / "a.txt"))
        self.sha = self.indexed()[0]

    def hold(self) -> None:
        living = ForeignProcess()
        self.addCleanup(living.stop)
        self.lock_path.write_text(json.dumps({"pid": living.pid, "host": socket.gethostname(),
                                              "command": "papierkram dokumente mails", "since": "2026-11-29T10:00:00"}),
                                  encoding="utf-8")

    def test_writing_commands_stop_while_another_run_holds_the_lock(self):
        self.hold()
        sidecar = self.store.find(self.sha).sidecar_path.read_bytes()
        for argv in (("dubletten", "suchen"), ("dubletten", "verknuepfen", self.sha[:8], "abcd1234"),
                     ("dubletten", "trennen", self.sha[:8], "abcd1234"), ("transkribieren", self.sha[:8])):
            out, err = self.run_fails("dokumente", *argv)
            self.assertIn("es läuft schon ein Archivlauf: 'papierkram dokumente mails'", out + err, argv)
        self.assertEqual(self.api_names(), ["a.txt"], "transkribieren sent nothing")
        self.assertEqual(self.store.find(self.sha).sidecar_path.read_bytes(), sidecar)
        self.assertTrue(self.lock_path.exists())

    def test_reading_commands_and_the_dry_run_take_no_lock(self):
        self.hold()
        self.run_ok("dokumente", "dubletten")
        self.run_ok("dokumente", "dubletten", "liste")
        self.run_ok("dokumente", "dubletten", "suchen", "--dry-run")

    def test_the_lock_is_held_during_the_run_and_released_afterwards(self):
        seen = []
        real_enter = ArchiveRunLock.__enter__

        def enter(lock):
            seen.append(lock.command)
            return real_enter(lock)

        with mock.patch.object(ArchiveRunLock, "__enter__", autospec=True, side_effect=enter):
            self.run_ok("dokumente", "dubletten", "suchen")
            self.run_ok("dokumente", "dubletten", "suchen", "--dry-run")
            self.run_ok("dokumente", "transkribieren", self.sha[:8])
        self.assertEqual(seen, ["papierkram dokumente dubletten suchen", "papierkram dokumente transkribieren"])
        self.assertFalse(self.lock_path.exists())

