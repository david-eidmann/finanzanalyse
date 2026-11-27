"""Data-loss cases of backup and restore: damaged or crashed databases, an unreachable cloud
drive, half-written and forged cloud files, keys."""
import datetime
import io
import json
import os
import sqlite3
import string
import subprocess
import sys
import unittest
from pathlib import Path

import pyrage
from pyrage import x25519

from finanzanalyse.app_context import AppContext
from finanzanalyse.backup.age_cipher import AgeCipher
from finanzanalyse.backup.backup_restorer import BackupRestorer
from finanzanalyse.backup.backup_service import BackupService
from finanzanalyse.backup.backup_verifier import BackupVerifier
from finanzanalyse.backup.bank_manifest import BankManifest
from finanzanalyse.backup.database_snapshot import DatabaseSnapshot
from finanzanalyse.backup.key_store import KeyStore
from finanzanalyse.cli.output import Output
from finanzanalyse.core.config import Config
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.core.errors import BackupError, BackupKeyError
from finanzanalyse.core.file_hash import FileHash
from finanzanalyse.core.log_setup import LogSetup
from finanzanalyse.db.database import Database
from support.backup_fixture import BackupFixture, count_accounts
from support.fake_keyring import FakeKeyring
from support.temp_dirs import TempDirTestCase

DAY = datetime.date(2026, 3, 15)
NEXT_DAY = DAY + datetime.timedelta(days=1)
GARBAGE = bytes(range(256)) * 20  # 5120 bytes, no SQLite header


def unused_drive() -> str | None:
    for letter in reversed(string.ascii_uppercase):
        if not Path(f"{letter}:\\").exists():
            return f"{letter}:\\"
    return None


def table_rows(path, table="t"):
    con = sqlite3.connect(path)
    try:
        return [r[0] for r in con.execute(f"SELECT x FROM {table} ORDER BY x")]
    finally:
        con.close()


class SnapshotSafetyTest(TempDirTestCase):
    def test_wal_left_by_a_crashed_process_is_part_of_the_snapshot(self):
        db = self.tmp / "live.db"
        code = ("import os, sqlite3, sys\n"
                "con = sqlite3.connect(sys.argv[1], isolation_level=None)\n"
                "con.execute('PRAGMA journal_mode = WAL')\n"
                "con.execute('CREATE TABLE t (x)')\n"
                "con.execute('INSERT INTO t VALUES (42)')\n"
                "os._exit(0)\n")  # dies without closing: the row exists only in live.db-wal
        subprocess.run([sys.executable, "-c", code, str(db)], check=True)
        self.assertGreater(Path(str(db) + "-wal").stat().st_size, 0)
        self.assertEqual(table_rows(DatabaseSnapshot.create(db, self.tmp / "snap.db")), [42])

    def test_snapshot_sees_committed_rows_only(self):
        with Database(self.tmp / "live.db") as db:
            db.execute("CREATE TABLE t (x)")
            db.execute("INSERT INTO t VALUES (1)")
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO t VALUES (2)")  # an import that is not committed yet
            snap = DatabaseSnapshot.create(self.tmp / "live.db", self.tmp / "snap.db")
            db.execute("COMMIT")
        self.assertEqual(table_rows(snap), [1])

    def test_unreadable_database_does_not_replace_a_good_snapshot(self):
        db, target = self.tmp / "live.db", self.tmp / "b" / "finanz-2026-03-15.db"
        with Database(db) as con:
            con.execute("CREATE TABLE t (x)")
            con.execute("INSERT INTO t VALUES (1)")
        DatabaseSnapshot.create(db, target)
        db.write_bytes(GARBAGE)
        with self.assertRaisesRegex(BackupError, "nicht geschrieben"):
            DatabaseSnapshot.create(db, target)
        self.assertEqual(table_rows(target), [1])
        self.assertEqual([p.name for p in target.parent.iterdir()], [target.name])

    def test_database_with_a_destroyed_page_does_not_replace_a_good_snapshot(self):
        db, target = self.tmp / "live.db", self.tmp / "snap.db"
        with Database(db) as con:
            con.execute("CREATE TABLE t (x INTEGER PRIMARY KEY, y TEXT)")
            con.execute("CREATE INDEX ix ON t (y)")
            with con.transaction():
                con.executemany("INSERT INTO t VALUES (?, ?)", [(i, f"zeile {i:05d}" * 20) for i in range(500)])
            con.checkpoint()
        DatabaseSnapshot.create(db, target)
        good = FileHash.sha256(target)
        with open(db, "r+b") as f:  # header stays valid, a page in the middle is destroyed
            f.seek(4096 * 3)
            f.write(b"\xff" * 4096)
        with self.assertRaises(BackupError):
            DatabaseSnapshot.create(db, target)
        self.assertEqual(FileHash.sha256(target), good)

    def test_folder_names_with_uri_characters(self):
        folder = self.tmp / "a#b 100%25 & c"
        folder.mkdir()
        with Database(folder / "live.db") as db:
            db.execute("CREATE TABLE t (x)")
            db.execute("INSERT INTO t VALUES (7)")
        self.assertEqual(table_rows(DatabaseSnapshot.create(folder / "live.db", folder / "snap.db")), [7])
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), [folder.name],
                         "nothing may be created next to the folder")


class DamagedDatabaseTest(BackupFixture):
    def damage(self):
        self.db.close()
        self.data_dir.db_path.write_bytes(GARBAGE)

    def test_failed_snapshot_keeps_older_backups_and_skips_rotation(self):
        for i in range(1, 15):
            self.service.run(DAY - datetime.timedelta(days=i))
        before = sorted(p.name for p in self.data_dir.backups.iterdir())
        cloud_before = sorted(p.name for p in (self.cloud / "db").iterdir())
        self.damage()
        result = self.service.run(DAY)
        self.assertFalse(result.ok)
        self.assertIn("nicht geschrieben", result.targets[0].error)
        self.assertIn("übersprungen", result.targets[1].error)
        self.assertEqual(sorted(p.name for p in self.data_dir.backups.iterdir()), before)
        self.assertEqual(sorted(p.name for p in (self.cloud / "db").iterdir()), cloud_before)

    def test_restore_replaces_an_unreadable_database_and_keeps_it(self):
        self.service.run(DAY)
        self.damage()
        report = BackupRestorer(self.service).restore("local")
        self.assertTrue(report.ok, report.problems)
        self.assertEqual(count_accounts(self.data_dir.db_path), 1)
        kept = list(self.data_dir.backups.glob("finanz-before-damaged-*.db"))
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_bytes(), GARBAGE)
        self.assertIn("nicht mehr lesbar", " ".join(report.lines))

    def test_restore_refuses_while_the_database_is_open_elsewhere(self):
        self.service.run(DAY)
        self.add_account("4712")  # self.db stays open, like a second program
        with self.assertRaisesRegex(BackupError, "geöffnet"):
            BackupRestorer(self.service).restore("local")
        self.assertEqual(self.db.query_one("SELECT count(*) FROM account")[0], 2, "nothing replaced")
        self.assertFalse((self.data_dir.root / "temp_restore_finanz.db").exists())

    def test_migration_of_a_damaged_database_is_refused(self):
        self.damage()
        with self.assertRaises(BackupError):
            self.service.safety_snapshot("migration")
        self.assertEqual(list(self.data_dir.backups.glob("finanz-before-migration-*")), [])


class CloudTroubleTest(BackupFixture):
    @unittest.skipUnless(os.name == "nt" and unused_drive(), "braucht einen freien Laufwerksbuchstaben")
    def test_cloud_drive_not_connected(self):
        offline = Config(backup_cloud_dir=unused_drive() + "backups\\fin", backup_keyring_service="test-svc")
        service = BackupService(self.data_dir, offline, self.keys)
        result = service.run(DAY)
        self.assertIsNone(result.targets[0].error, "the local backup does not depend on the cloud")
        self.assertIn("Laufwerk", result.targets[1].error)
        self.assertFalse(result.ok)
        with self.assertRaisesRegex(BackupError, "Laufwerk"):
            BackupRestorer(service).restore("cloud")
        report = BackupVerifier(service).verify()
        self.assertIn("Laufwerk", " ".join(report.problems))

    def test_half_written_cloud_snapshot(self):
        self.service.run(DAY)
        blob = self.cloud / "db" / "finanz-2026-03-15.db.age"
        blob.write_bytes(blob.read_bytes()[:blob.stat().st_size // 2])
        report = BackupVerifier(self.service).verify()
        self.assertIn("entschlüsseln", " ".join(report.problems))
        text = " ".join(report.lines)
        self.assertIn("settings-2026-03-15.toml.age", text, "the other checks still run")
        self.assertIn("1 von 1 Bankdateien", text)
        self.add_account("4712")
        self.db.close()
        with self.assertRaises(BackupError):
            BackupRestorer(self.service).restore("cloud")
        self.assertEqual(count_accounts(self.data_dir.db_path), 2, "the live database is untouched")
        self.assertEqual(list(self.data_dir.backups.glob("finanz-before-restore-*")), [])

    def test_verify_reports_a_cloud_that_lags_behind(self):
        self.service.run(DAY)
        local_only = BackupService(self.data_dir, Config(backup_keyring_service="test-svc"), self.keys)
        self.assertTrue(local_only.run(NEXT_DAY).ok)
        report = BackupVerifier(self.service).verify()
        self.assertFalse(report.ok)
        self.assertIn("16.03.2026", " ".join(report.problems))

    def test_changed_bank_file_is_reported_and_its_old_copy_stays(self):
        self.service.run(DAY)
        old_sha = FileHash.sha256(self.bank_file)
        self.bank_file.write_text("in Excel gespeichert", encoding="utf-8")
        result = self.service.run(NEXT_DAY)
        self.assertTrue(result.ok)
        self.assertIn("testbank/4711/2026-03_umsatz.csv", " ".join(result.warnings))
        self.assertIn(result.warnings[0], result.complaints())
        entry = self.service.load_manifest(self.keys.cipher()).entries["testbank/4711/2026-03_umsatz.csv"]
        self.assertEqual(entry.replaced, [old_sha])
        self.assertTrue((self.cloud / "bank" / f"{old_sha}.age").is_file())
        self.assertEqual(self.service.run(NEXT_DAY).warnings, [], "reported once")

    def forge_manifest(self, files: dict) -> None:
        """what somebody with write access to the cloud folder can do: only the public key is needed"""
        recipient = x25519.Recipient.from_str((self.cloud / "recipient.txt").read_text(encoding="utf-8").strip())
        doc = json.dumps({"version": 1, "files": files}).encode("utf-8")
        (self.cloud / "bank_manifest.json.age").write_bytes(pyrage.encrypt(doc, [recipient]))

    def test_forged_manifest_cannot_write_outside_the_bank_folder(self):
        self.service.run(DAY)
        sha = FileHash.sha256(self.bank_file)
        fresh = DataDir(self.tmp / "neu" / "daten")
        restorer = BackupRestorer(BackupService(fresh, self.config, self.keys))
        for path in ("../../boese.csv", "/boese.csv", "C:/boese.csv", "a/../../../boese.csv", "a\\..\\..\\boese.csv"):
            with self.subTest(path=path):
                self.forge_manifest({path: {"sha256": sha, "size": 1, "added": "2026-03-15"}})
                report = restorer.restore("cloud", with_bank=True)
                self.assertIn("unlesbar", " ".join(report.problems))
                self.assertEqual([p.name for p in self.tmp.rglob("boese.csv")], [])
        self.forge_manifest({"a/b.csv": {"sha256": "../../db/x", "size": 1, "added": "2026-03-15"}})
        self.assertIn("unlesbar", " ".join(restorer.restore("cloud", with_bank=True).problems))

    def test_one_broken_bank_copy_does_not_stop_the_others(self):
        second = self.bank_file.with_name("2026-04_umsatz.csv")
        second.write_text("Buchung;Betrag\n01.04.2026;-1,00\n", encoding="utf-8")
        self.service.run(DAY)
        broken = self.cloud / "bank" / f"{FileHash.sha256(self.bank_file)}.age"
        broken.write_bytes(broken.read_bytes()[:40])
        fresh = DataDir(self.tmp / "neu" / "daten")
        report = BackupRestorer(BackupService(fresh, self.config, self.keys)).restore("cloud", with_bank=True)
        self.assertEqual(len(report.problems), 1)
        self.assertIn("2026-03_umsatz.csv", report.problems[0])
        self.assertEqual((fresh.bank / "testbank" / "4711" / second.name).read_bytes(), second.read_bytes())
        self.assertFalse((fresh.bank / "testbank" / "4711" / self.bank_file.name).exists())
        full = BackupVerifier(self.service).verify(full=True)
        self.assertIn("2026-03_umsatz.csv", " ".join(full.problems))

    def test_restore_with_settings_needs_a_daily_snapshot_before_anything_changes(self):
        self.service.run(DAY)
        other = self.tmp / "irgendein_name.db"
        other.write_bytes((self.data_dir.backups / "finanz-2026-03-15.db").read_bytes())
        self.add_account("4712")
        self.db.close()
        with self.assertRaisesRegex(BackupError, "Tagesstand"):
            BackupRestorer(self.service).restore(file=other, with_settings=True)
        self.assertEqual(count_accounts(self.data_dir.db_path), 2)


class KeyHandlingTest(BackupFixture):
    def test_import_ignores_bom_quotes_and_line_ends(self):
        identity = AgeCipher.generate_identity()
        for text in ("\ufeff" + identity + "\r\n", "ï»¿" + identity + "\n", f'  "{identity}"  '):
            with self.subTest(text=text[:6]):
                store = KeyStore("svc", backend=FakeKeyring())
                self.assertEqual(store.import_identity(text), identity)
                self.assertEqual(store.require(), identity)
        with self.assertRaises(BackupKeyError):
            KeyStore("svc", backend=FakeKeyring()).import_identity(identity[:30])

    def test_manifest_rejects_unsafe_entries(self):
        good = {"sha256": "a" * 64, "size": 1, "added": "2026-03-15"}
        ok = BankManifest.from_json(json.dumps({"version": 1, "files": {"bank/konto/x.csv": good}}).encode())
        self.assertEqual(ok.entries["bank/konto/x.csv"].replaced, [])
        bad = [{"": good}, {"a//b": good}, {"./a": good}, {"a/..": good}, {"a:b": good},
               {"a/b": dict(good, sha256="A" * 64)}, {"a/b": dict(good, replaced=["kurz"])},
               {"a/b": dict(good, replaced="a" * 64)}, {"a/b": dict(good, unbekannt=1)}]
        for files in bad:
            with self.subTest(files=files):
                with self.assertRaises(BackupError):
                    BankManifest.from_json(json.dumps({"version": 1, "files": files}).encode())

    def test_failed_automatic_backup_is_shown_to_gunnar(self):
        out = io.StringIO()
        ctx = AppContext(self.data_dir, Output(out, io.StringIO()), key_backend=FakeKeyring())  # no key
        result = ctx.backup_if_due()
        self.assertIsNone(result.targets[0].error)
        self.assertIn("Achtung: Sicherung Cloud: FEHLER Kein Sicherungsschlüssel", out.getvalue())
        self.assertIsNone(ctx.backup_if_due(), "not due again right after a local backup")

    def test_the_key_never_reaches_the_log(self):
        LogSetup.configure(self.data_dir.log_path, verbose=True)
        store = KeyStore("log-svc", backend=FakeKeyring())
        identity = store.create()
        store.import_identity(identity, replace=True)
        with self.assertRaises(BackupKeyError):
            store.import_identity(identity[:-3], replace=True)  # a mistyped key ends up in an error
        with self.assertRaises(BackupKeyError):
            KeyStore("log-svc", backend=store.backend).create()
        service = BackupService(self.data_dir, self.config, store)
        service.run(DAY)
        BackupVerifier(service).verify(full=True)
        LogSetup.reset()
        log = self.data_dir.log_path.read_text(encoding="utf-8")
        self.assertIn("backup key created", log)
        self.assertNotIn(identity, log)
        self.assertNotIn(identity[:30], log)
        for p in list(self.cloud.rglob("*")) + list(self.data_dir.backups.rglob("*")):
            if p.is_file():
                self.assertNotIn(identity.encode(), p.read_bytes(), p)


if __name__ == "__main__":
    unittest.main()
