import datetime
import os
import sqlite3
import unittest

from finanzanalyse.backup.age_cipher import AgeCipher
from finanzanalyse.backup.backup_layout import BackupLayout
from finanzanalyse.backup.backup_restorer import BackupRestorer
from finanzanalyse.backup.backup_rotation import BackupRotation
from finanzanalyse.backup.backup_service import BackupService
from finanzanalyse.backup.backup_verifier import BackupVerifier
from finanzanalyse.backup.bank_manifest import BankManifest
from finanzanalyse.backup.database_snapshot import DatabaseSnapshot
from finanzanalyse.backup.key_store import KeyStore
from finanzanalyse.core.config import Config
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.core.errors import BackupError, BackupKeyError
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import MigrationRunner
from support.backup_fixture import BackupFixture, count_accounts
from support.fake_keyring import FakeKeyring
from support.scratch_dirs import TempDirTestCase

DAY = datetime.date(2026, 3, 15)


class SnapshotAndRotationTest(TempDirTestCase):
    def test_snapshot_of_live_wal_database(self):
        with Database(self.tmp / "live.db") as db:
            db.execute("CREATE TABLE t (x)")
            db.execute("INSERT INTO t VALUES (1)")  # still in the WAL
            target = DatabaseSnapshot.create(self.tmp / "live.db", self.tmp / "b" / "snap.db")
            con = sqlite3.connect(target)
            self.assertEqual(con.execute("SELECT x FROM t").fetchone()[0], 1)
            self.assertEqual(con.execute("PRAGMA journal_mode").fetchone()[0], "delete")
            con.close()
        self.assertEqual(sorted(p.name for p in (self.tmp / "b").iterdir()), ["snap.db"])

    def test_snapshot_missing_db(self):
        with self.assertRaises(BackupError):
            DatabaseSnapshot.create(self.tmp / "none.db", self.tmp / "x.db")

    def test_rotation_keeps_recent_days_and_newest_per_month(self):
        start = datetime.date(2026, 1, 1)
        for i in range(70):  # 1 Jan .. 11 Mar, plus encrypted twins and foreign files
            day = start + datetime.timedelta(days=i)
            (self.tmp / BackupLayout.db_name(day)).write_bytes(b"x")
            (self.tmp / (BackupLayout.settings_name(day) + ".age")).write_bytes(b"x")
        (self.tmp / "finanz-2026-02-30.db").write_bytes(b"x")
        (self.tmp / "notiz.txt").write_bytes(b"x")
        BackupRotation(keep_days=10).rotate(self.tmp)
        dbs = sorted(p.name for p in self.tmp.glob("finanz-2026-??-??.db"))
        # older than the 10 newest: per month the newest of those (March 1st for March)
        expected = ["finanz-2026-01-31.db", "finanz-2026-02-28.db", "finanz-2026-03-01.db"] + \
                   [f"finanz-2026-03-{d:02d}.db" for d in range(2, 12)]
        self.assertEqual(dbs, sorted(expected + ["finanz-2026-02-30.db"]))
        self.assertEqual(len(list(self.tmp.glob("settings-*.toml.age"))), 13)
        self.assertTrue((self.tmp / "notiz.txt").exists())


class CipherAndKeyTest(TempDirTestCase):
    def test_round_trip_and_wrong_key(self):
        a = AgeCipher(AgeCipher.generate_identity())
        b = AgeCipher(AgeCipher.generate_identity())
        src = self.tmp / "plain.bin"
        src.write_bytes(os.urandom(300_000))
        enc = a.encrypt_file(src, self.tmp / "x.age")
        self.assertTrue(enc.read_bytes().startswith(b"age-encryption.org/v1\n"))
        self.assertEqual(a.decrypt_file(enc, self.tmp / "back.bin").read_bytes(), src.read_bytes())
        with self.assertRaises(BackupError):
            b.decrypt_file(enc, self.tmp / "nope.bin")
        self.assertFalse((self.tmp / "nope.bin").exists())
        self.assertEqual(a.decrypt_bytes(a.encrypt_bytes(b"abc"), "t"), b"abc")

    def test_key_store(self):
        store = KeyStore("svc", backend=FakeKeyring())
        with self.assertRaises(BackupKeyError):
            store.require()
        identity = store.create()
        self.assertTrue(identity.startswith("AGE-SECRET-KEY-1"))
        with self.assertRaises(BackupKeyError):
            store.create()
        other = AgeCipher.generate_identity()
        with self.assertRaises(BackupKeyError):
            store.import_identity(other)
        store.import_identity(" " + other + "\n", replace=True)
        self.assertEqual(store.require(), other)
        with self.assertRaises(BackupKeyError):
            store.import_identity("kein schluessel", replace=True)
        store.delete()
        self.assertIsNone(store.get())

    def test_manifest_keeps_deleted_files(self):
        m = BankManifest()
        m.update({"a/1.csv": ("1" * 64, 5), "a/2.csv": ("2" * 64, 6)}, DAY)
        m.update({"a/1.csv": ("1" * 64, 5)}, DAY + datetime.timedelta(days=1))
        again = BankManifest.from_json(m.to_json())
        self.assertEqual(again.entries["a/2.csv"].missing_since, "2026-03-16")
        self.assertIsNone(again.entries["a/1.csv"].missing_since)
        with self.assertRaises(BackupError):
            BankManifest.from_json(b"{}")


class BackupRoundTripTest(BackupFixture):
    def test_run_writes_local_plain_and_cloud_encrypted(self):
        result = self.service.run(DAY)
        self.assertTrue(result.ok, result.errors)
        local = self.data_dir.backups
        self.assertTrue((local / "finanz-2026-03-15.db").is_file())
        self.assertTrue((local / "settings-2026-03-15.toml").is_file())
        self.assertTrue((local / "state-2026-03-15.toml").is_file())
        self.assertTrue((self.cloud / "db" / "state-2026-03-15.toml.age").is_file())
        cloud_files = [p for p in self.cloud.rglob("*") if p.is_file()]
        for p in cloud_files:
            if p.name not in ("recipient.txt", "cloud_id.txt"):
                self.assertTrue(p.name.endswith(".age"), p)
                self.assertTrue(p.read_bytes().startswith(b"age-encryption.org/v1"), p)
        self.assertNotIn("4711", " ".join(str(p.relative_to(self.cloud)) for p in cloud_files),
                         "cloud names must not reveal account numbers")
        self.assertEqual(result.targets[1].bank_files_uploaded, 1)
        self.assertEqual(self.service.run(DAY).targets[1].bank_files_uploaded, 0, "each file once")

    def test_verify_ok_and_detects_missing_bank_copy(self):
        self.service.run(DAY)
        report = BackupVerifier(self.service).verify(full=True)
        self.assertTrue(report.ok, report.problems)
        (self.bank_file.parent / "neu.csv").write_text("neu", encoding="utf-8")
        report = BackupVerifier(self.service).verify()
        self.assertFalse(report.ok)
        self.assertIn("neu.csv", " ".join(report.problems))

    def test_verify_detects_corrupt_cloud_snapshot(self):
        self.service.run(DAY)
        blob = self.cloud / "db" / "finanz-2026-03-15.db.age"
        data = bytearray(blob.read_bytes())
        data[-20] ^= 0xFF
        blob.write_bytes(bytes(data))
        self.assertFalse(BackupVerifier(self.service).verify().ok)

    def test_other_key_is_refused_for_the_cloud_folder(self):
        self.service.run(DAY)
        foreign = KeyStore("test-svc", backend=FakeKeyring())
        foreign.create()
        result = BackupService(self.data_dir, self.config, foreign).run(DAY)
        self.assertEqual(result.targets[0].error, None)
        self.assertIn("anderen Schlüssel", result.targets[1].error)

    def test_missing_key_fails_cloud_only(self):
        self.keys.delete()
        result = self.service.run(DAY)
        self.assertIsNone(result.targets[0].error)
        self.assertIn("Kein Sicherungsschlüssel", result.targets[1].error)
        self.assertFalse(self.cloud.exists(), "nothing is written to the cloud without a key")

    def test_restore_local_over_existing_database(self):
        self.service.run(DAY)
        self.add_account("4712")
        self.db.close()
        report = BackupRestorer(self.service).restore("local")
        self.assertTrue(report.ok, report.problems)
        self.assertEqual(count_accounts(self.data_dir.db_path), 1)
        saved = list(self.data_dir.backups.glob("finanz-before-restore-*.db"))
        self.assertEqual(len(saved), 1)
        self.assertEqual(count_accounts(saved[0]), 2)
        self.assertFalse(os.path.exists(str(self.data_dir.db_path) + "-wal"))
        self.db = Database(self.data_dir.db_path)  # usable again, for tearDown

    def test_restore_on_new_machine_from_cloud(self):
        self.service.run(DAY)
        fresh = DataDir(self.tmp / "neuer_rechner" / "daten")
        config = Config(backup_cloud_dir=str(self.cloud), backup_keyring_service="test-svc")
        service = BackupService(fresh, config, self.keys)
        report = BackupRestorer(service).restore("cloud", day=DAY, with_settings=True, with_bank=True)
        self.assertTrue(report.ok, report.problems)
        self.assertEqual(count_accounts(fresh.db_path), 1)
        self.assertEqual(Config.load(fresh.settings_path), self.config)
        restored = fresh.bank / "testbank" / "4711" / "2026-03_umsatz.csv"
        self.assertEqual(restored.read_bytes(), self.bank_file.read_bytes())

    def test_restore_settings_brings_state_back_too(self):
        self.service.run(DAY)
        state = self.data_dir.state_path.read_bytes()
        fresh = DataDir(self.tmp / "neuer_rechner" / "daten")
        config = Config(backup_cloud_dir=str(self.cloud), backup_keyring_service="test-svc")
        report = BackupRestorer(BackupService(fresh, config, self.keys)).restore(
            "cloud", day=DAY, with_settings=True)
        self.assertTrue(report.ok, report.problems)
        self.assertEqual(fresh.state_path.read_bytes(), state)

    def test_backup_without_state_copy_is_still_restorable_and_verifiable(self):
        """backups from before state.toml existed"""
        self.service.run(DAY)
        for p in [*self.data_dir.backups.glob("state-*"), *(self.cloud / "db").glob("state-*")]:
            p.unlink()
        self.assertTrue(BackupVerifier(self.service).verify().ok)
        fresh = DataDir(self.tmp / "neuer_rechner" / "daten")
        config = Config(backup_cloud_dir=str(self.cloud), backup_keyring_service="test-svc")
        report = BackupRestorer(BackupService(fresh, config, self.keys)).restore(
            "cloud", day=DAY, with_settings=True)
        self.assertTrue(report.ok, report.problems)
        self.assertFalse(fresh.state_path.exists())

    def test_verify_finds_a_damaged_state_copy_in_the_cloud(self):
        self.service.run(DAY)
        (self.cloud / "db" / "state-2026-03-15.toml.age").write_bytes(b"kaputt")
        self.assertFalse(BackupVerifier(self.service).verify().ok)

    def test_restore_errors(self):
        restorer = BackupRestorer(self.service)
        with self.assertRaises(BackupError):
            restorer.restore("local")  # nothing backed up yet
        self.service.run(DAY)
        with self.assertRaises(BackupError):
            restorer.restore("cloud", day=DAY - datetime.timedelta(days=1))
        broken = self.tmp / "finanz-2026-01-01.db"
        broken.write_bytes(b"kein sqlite")
        with self.assertRaises(BackupError):
            restorer.restore(file=broken)
        self.assertEqual(count_accounts(self.data_dir.db_path), 1, "a bad snapshot changes nothing")

    def test_run_if_due(self):
        now = datetime.datetime(2026, 3, 15, 12, 0)
        self.assertIsNotNone(self.service.run_if_due(now))
        snap = self.data_dir.backups / BackupLayout.db_name(now.date())
        os.utime(snap, (now.timestamp() - 3600,) * 2)
        self.assertIsNone(self.service.run_if_due(now))
        os.utime(snap, (now.timestamp() - 7 * 3600,) * 2)
        self.assertIsNotNone(self.service.run_if_due(now))

    def test_safety_snapshots_are_pruned(self):
        for i in range(7):
            name = f"finanz-before-migration-20260101-0000{i:02d}.db"
            (self.data_dir.backups / name).write_bytes(b"x")
        self.service.safety_snapshot("migration")
        self.assertEqual(len(list(self.data_dir.backups.glob("finanz-before-migration-*.db"))),
                         BackupService.SAFETY_COPIES_KEPT)


if __name__ == "__main__":
    unittest.main()
