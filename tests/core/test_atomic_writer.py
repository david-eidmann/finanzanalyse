import os
import unittest
from unittest import mock

from papierkram.core.atomic_writer import AtomicWriter
from papierkram.core.file_hash import FileHash
from support.scratch_dirs import TempDirTestCase


class AtomicWriterTest(TempDirTestCase):
    def test_write_replaces_and_leaves_no_temp(self):
        target = self.tmp / "sub" / "a.txt"
        AtomicWriter(target).write_text("eins")
        AtomicWriter(target).write_text("zwei")
        self.assertEqual(target.read_text(encoding="utf-8"), "zwei")
        self.assertEqual(sorted(p.name for p in target.parent.iterdir()), ["a.txt"])

    def test_replace_waits_for_a_reader_that_briefly_holds_the_target(self):
        # Windows refuses os.replace while another process has the target open (seen on a cost ledger)
        target = self.tmp / "a.txt"
        AtomicWriter(target).write_text("eins")
        real, refusals = os.replace, [PermissionError(5, "Access is denied"), PermissionError(5, "Access is denied")]

        def replace(source, destination):
            if refusals:
                raise refusals.pop()
            real(source, destination)

        with mock.patch("papierkram.core.atomic_writer.os.replace", replace), \
                mock.patch("papierkram.core.atomic_writer.time.sleep"):
            AtomicWriter(target).write_text("zwei")
        self.assertEqual("zwei", target.read_text(encoding="utf-8"))

    def test_replace_gives_up_when_the_target_stays_locked(self):
        target = self.tmp / "a.txt"
        AtomicWriter(target).write_text("eins")
        with mock.patch("papierkram.core.atomic_writer.os.replace", side_effect=PermissionError(5, "denied")), \
                mock.patch("papierkram.core.atomic_writer.time.sleep"):
            with self.assertRaises(PermissionError):
                AtomicWriter(target).write_text("zwei")
        self.assertEqual("eins", target.read_text(encoding="utf-8"))
        self.assertEqual(["a.txt"], sorted(p.name for p in target.parent.iterdir()))

    def test_failure_keeps_old_file_and_removes_temp(self):
        target = self.tmp / "a.txt"
        target.write_text("alt", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            with AtomicWriter(target).temp_file() as tmp:
                self.assertEqual(tmp.name, "temp_a.txt")
                tmp.write_text("halb", encoding="utf-8")
                raise RuntimeError("abbruch")
        self.assertEqual(target.read_text(encoding="utf-8"), "alt")
        self.assertFalse((self.tmp / "temp_a.txt").exists())

    def test_writer_must_produce_file(self):
        with self.assertRaises(FileNotFoundError):
            with AtomicWriter(self.tmp / "b.bin").temp_file():
                pass

    def test_copy_from(self):
        source = self.tmp / "quelle.bin"
        source.write_bytes(b"x" * (AtomicWriter.CHUNK + 5))
        target = AtomicWriter(self.tmp / "ziel" / "kopie.bin").copy_from(source)
        self.assertEqual(FileHash.sha256(target), FileHash.sha256(source))
        with self.assertRaises(FileNotFoundError):
            AtomicWriter(target).copy_from(self.tmp / "fehlt.bin")
        self.assertEqual(FileHash.sha256(target), FileHash.sha256(source), "the old copy stays")
        self.assertEqual([p.name for p in target.parent.iterdir()], ["kopie.bin"])

    def test_sha256(self):
        p = AtomicWriter(self.tmp / "h.bin").write_bytes(b"abc")
        self.assertEqual(FileHash.sha256(p),
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


if __name__ == "__main__":
    unittest.main()
