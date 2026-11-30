"""The archive never loses a document: a source leaves the inbox only after the stored original was
re-hashed, the sidecar read back and the index holds it. Every failure in between keeps the source,
leaves nothing half-stored in the index, gives exit 1 - and the next run recovers."""
import sqlite3
from pathlib import Path
from unittest import mock

from documents.intake.intake_case import IntakeCase
from finanzanalyse.core.atomic_writer import AtomicWriter
from finanzanalyse.documents.archive.archive_session import ArchiveSession
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.transcription.errors import (ApiCallError, TranscriptionRefusedError,
                                                          TranscriptionTruncatedError)
from finanzanalyse.documents.transcription.document_limits import DocumentLimits

DATA = "Erfundener Brief der Beispielwerke.\n"


class StoreFailureTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.source = self.drop("brief.txt", DATA)
        self.sha256 = self.sha(self.source)

    def assert_kept(self, out: str, fragment: str):
        self.assertTrue(self.source.is_file(), "the source must stay")
        self.assertEqual(self.source.read_text(encoding="utf-8"), DATA)
        self.assertEqual(self.indexed(), [])
        self.assertIn(fragment, out)
        self.assertIn("Fehlgeschlagen (die Dateien bleiben, wo sie sind):", out)

    def recovers(self):
        """the paid answer was lost: the next run does not pay again on its own, --nochmal does"""
        self.assertIn("schon einmal an die API geschickt und bezahlt", self.run_fails("dokumente", "intake")[0])
        out = self.run_ok("dokumente", "intake", "--nochmal")
        self.assertFalse(self.source.exists())
        self.assertEqual(self.indexed(), [self.sha256])
        stored = [n for n in self.store_files() if not n.split("/")[-1].startswith("temp_")]
        self.assertEqual(len(stored), 2, stored)
        self.assertEqual(self.store.find(self.sha256).original_path.read_text(encoding="utf-8"), DATA)
        return out

    def test_copy_fails(self):
        def broken(writer, source):
            writer.temp_path.parent.mkdir(parents=True, exist_ok=True)
            writer.temp_path.write_bytes(b"halb")
            raise OSError(28, "No space left on device")

        with mock.patch.object(AtomicWriter, "copy_from", broken):
            out, _ = self.run_fails("dokumente", "intake")
        self.assert_kept(out, "brief.txt: Dateifehler (No space left on device)")
        self.assertEqual(self.store_files(), ["2026/temp_2026-11-14_brief_%s.txt" % self.sha256[:8]],
                         "a crash leaves only the temp file (the real AtomicWriter would remove it)")
        self.recovers()

    def test_hash_mismatch_of_the_copy(self):
        original = AtomicWriter.copy_from

        def corrupting(writer, source):
            result = original(writer, source)
            writer.path.write_bytes(b"verfaelscht")
            return result

        with mock.patch.object(AtomicWriter, "copy_from", corrupting):
            out, _ = self.run_fails("dokumente", "intake")
        self.assert_kept(out, "nichts gespeichert")
        self.assertEqual(self.store_files(), [], "the bad copy is removed")
        self.recovers()

    def test_sidecar_write_fails(self):
        with mock.patch.object(Sidecar, "write", side_effect=OSError(13, "Permission denied")):
            out, _ = self.run_fails("dokumente", "intake")
        self.assert_kept(out, "brief.txt: Dateifehler (Permission denied)")
        self.assertEqual(len(self.store_files()), 1, "the original without sidecar stays for the next run")
        self.assertIn("ohne Begleitdatei", self.run_ok("dokumente", "reindex"))
        self.recovers()
        self.assertEqual(len(self.api.requests), 2, "transcribed again, the leftover original reused")

    def test_sidecar_reads_back_differently(self):
        real_read = Sidecar.read

        def other(path):
            s = real_read(path)
            return Sidecar(s.header.replace(titel="anders"), s.text)

        with mock.patch.object(Sidecar, "read", side_effect=other):
            out, _ = self.run_fails("dokumente", "intake")
        self.assert_kept(out, "liest sich nach dem Schreiben anders zurück")
        # caught before the rename: no sidecar written, the original stays alone for the next run
        self.assertEqual(len(self.store_files()), 1)
        out = self.run_ok("dokumente", "intake", "--nochmal")      # the paid answer was lost: only on purpose
        self.assertIn("neu", out)
        self.assertFalse(self.source.exists())
        self.assertEqual(len(self.store_files()), 2, "the leftover original is reused, never copied twice")
        self.assertEqual(self.indexed(), [self.sha256])

    def recovers_after_sidecar_left_behind(self):
        # the sidecar was written (and is fine on disk): the next run sees a duplicate and releases
        out = self.run_ok("dokumente", "intake")
        self.assertIn("schon im Archiv", out)
        self.assertFalse(self.source.exists())
        self.assertEqual(self.indexed(), [self.sha256])

    def test_index_write_fails(self):
        failing = mock.Mock(side_effect=sqlite3.OperationalError("database is locked"))
        with mock.patch.object(ArchiveSession, "index_document", failing):
            out, _ = self.run_fails("dokumente", "intake")
        self.assertTrue(self.source.is_file())
        self.assertIn("brief.txt: Dokumentenindex nicht geschrieben (OperationalError: database is locked)", out)
        self.assertEqual(len(self.store_files()), 2, "stored, but the source waits for the index")
        self.recovers_after_sidecar_left_behind()

    def test_source_changed_while_storing(self):
        real = AtomicWriter.copy_from

        def copy_then_touch(writer, source):
            result = real(writer, source)
            if writer.path.suffix == ".txt":
                Path(source).write_text(DATA + "nachgetragen\n", encoding="utf-8")
            return result

        with mock.patch.object(AtomicWriter, "copy_from", copy_then_touch):
            out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("hat sich während der Ablage geändert", out)
        self.assertTrue(self.source.is_file())


class CrashLeftoverTest(IntakeCase):
    def test_temp_and_original_without_sidecar_are_recovered(self):
        source = self.drop("brief.txt", DATA)
        sha = self.sha(source)
        year = self.data / "dokumente" / "2025"
        self.put(year / f"temp_2025-01-01_alt_{sha[:8]}.txt", "halb")
        leftover = self.put(year / f"2025-01-01_alt_{sha[:8]}.txt", DATA)
        out = self.run_ok("dokumente", "intake")
        self.assertFalse(source.exists())
        doc = self.store.find(sha)
        self.assertEqual(doc.original_path, leftover, "the leftover original is reused, not copied twice")
        self.assertEqual(self.indexed(), [sha])
        self.assertEqual(len([n for n in self.store_files() if not n.split("/")[-1].startswith("temp_")]), 2)
        reindex = self.run_ok("dokumente", "reindex")
        self.assertIn("1 Problem(e)", reindex)
        self.assertIn("liegengebliebene Zwischendatei", reindex)          # the temp_* leftover, named
        self.assertIn("neu", out)

    def test_unreadable_sidecar_of_the_same_content_blocks_a_second_copy(self):
        source = self.drop("brief.txt", DATA)
        sha = self.sha(source)
        self.run_ok("dokumente", "intake", str(self.put(self.outside / "x.txt", DATA)))
        doc = self.store.find(sha)
        doc.sidecar_path.write_text("kaputt", encoding="utf-8")
        out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("erst die Begleitdatei reparieren", out)
        self.assertTrue(source.exists())
        self.assertEqual(len(self.store_files()), 2)


class NamedFailureTest(IntakeCase):
    def test_each_named_failure_keeps_its_file_and_the_run_goes_on(self):
        self.api.results.update({
            "abgelehnt.txt": TranscriptionRefusedError("abgelehnt.txt: das Modell hat abgelehnt"),
            "lang.txt": TranscriptionTruncatedError("lang.txt: Antwort abgeschnitten (max_tokens) - nichts gespeichert"),
            "netz.txt": ApiCallError("netz.txt: API nicht erreichbar", status=503, retryable=True),
        })
        files = [self.drop(n, f"Inhalt {n}.\n") for n in ("abgelehnt.txt", "lang.txt", "netz.txt", "gut.txt")]
        files.append(self.drop("tabelle.xlsx", "x"))
        files.append(self.drop("kaputt.pdf", b"%PDF-1.4 kein echtes pdf"))
        files.append(self.drop("riesig.txt", "x" * 2000))
        with mock.patch.object(DocumentLimits, "max_file_bytes", return_value=1000):
            out, err = self.run_fails("dokumente", "intake")
        failed = out[out.index("Fehlgeschlagen"):]
        for fragment in ("abgelehnt.txt: das Modell hat abgelehnt", "lang.txt: Antwort abgeschnitten",
                         "netz.txt: API nicht erreichbar", "tabelle.xlsx: Dateityp '.xlsx' wird nicht transkribiert",
                         "kaputt.pdf: PDF ist beschädigt", "riesig.txt: 0.0 MB - für die API sind höchstens"):
            self.assertIn(fragment, failed)
        self.assertIn("6 Datei(en) nicht abgelegt", err)
        for path in files:
            self.assertEqual(path.exists(), path.name != "gut.txt", path.name)
        self.assertEqual(len(self.indexed()), 1)
        self.assertEqual(len(self.store_files()), 2, "nothing half-stored")

    def test_too_large_goes_locally(self):
        self.drop("riesig.txt", "x" * 2000, local=True)
        with mock.patch.object(DocumentLimits, "max_file_bytes", return_value=1000):
            self.run_ok("dokumente", "intake")
        self.assertEqual(len(self.indexed()), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
