"""The cloud folder's identity (cloud_id.txt + [backup] cloud_id): a backup run never starts a
fresh backup folder on a wrong or empty volume under the configured path."""
import datetime
import os
import shutil
import unittest

from finanzanalyse.backup.backup_service import BackupService
from finanzanalyse.backup.backup_verifier import BackupVerifier
from finanzanalyse.core.config import Config
from finanzanalyse.core.errors import ConfigError
from support.backup_fixture import BackupFixture
from support.drives import unused_drive
from support.scratch_dirs import TempDirTestCase

DAY = datetime.date(2026, 3, 15)
OTHER_ID = "0123456789abcdef0123456789abcdef"


class CloudIdentityTest(BackupFixture):
    @property
    def marker(self):
        return self.cloud / "cloud_id.txt"

    def settings_id(self):
        return Config.load(self.data_dir.settings_path).backup_cloud_id

    def cloud_error(self, adopt=False):
        result = self.service.run(DAY, adopt_cloud=adopt)
        self.assertIsNone(result.targets[0].error, "the local backup never depends on the cloud")
        return result.targets[1].error

    def test_first_run_marks_the_folder_and_remembers_the_id(self):
        self.assertIsNone(self.cloud_error())
        cloud_id = self.marker.read_text(encoding="utf-8").strip()
        self.assertRegex(cloud_id, r"^[0-9a-f]{32}$")
        self.assertEqual(self.settings_id(), cloud_id)
        day_copy = Config.load(self.data_dir.backups / "settings-2026-03-15.toml")
        self.assertEqual(day_copy.backup_cloud_id, cloud_id, "the day's settings copy has the id already")
        self.assertIsNone(self.cloud_error(), "the second run finds its own marker")
        self.assertEqual(self.marker.read_text(encoding="utf-8").strip(), cloud_id)

    def test_vanished_folder_is_not_created_again(self):
        """Google Drive not started / another volume under G: - the folder is simply not there"""
        self.service.run(DAY)
        shutil.rmtree(self.cloud)
        error = self.cloud_error()
        self.assertIn("fehlt, obwohl schon dorthin gesichert wurde", error)
        self.assertIn("--adopt-cloud", error)
        self.assertFalse(self.cloud.exists(), "nothing may be created on the wrong volume")
        self.assertIsNone(self.cloud_error(adopt=True))
        self.assertEqual(self.marker.read_text(encoding="utf-8").strip(), self.settings_id())

    def test_folder_without_marker_is_refused(self):
        self.service.run(DAY)
        cloud_id = self.settings_id()
        self.marker.unlink()
        self.assertIn("fehlt die Kennung", self.cloud_error())
        self.assertFalse(self.marker.exists())
        self.assertIsNone(self.cloud_error(adopt=True))
        self.assertEqual(self.marker.read_text(encoding="utf-8").strip(), cloud_id, "local id kept")

    def test_folder_with_another_marker_is_refused(self):
        self.service.run(DAY)
        self.marker.write_text(OTHER_ID + "\n", encoding="utf-8")
        self.assertIn("Kennung 01234567", self.cloud_error())
        self.assertIsNone(self.cloud_error(adopt=True))
        self.assertEqual(self.settings_id(), OTHER_ID, "adopting takes over the folder's id")
        self.assertEqual(self.marker.read_text(encoding="utf-8").strip(), OTHER_ID)

    def test_malformed_marker_counts_as_foreign(self):
        self.service.run(DAY)
        self.marker.write_text("kaputt\n", encoding="utf-8")
        self.assertIn("Kennung ?", self.cloud_error())

    def test_existing_backup_folder_is_taken_over_by_a_fresh_installation(self):
        """new machine: settings restored without id (or from before the first cloud run)"""
        self.service.run(DAY)
        cloud_id = self.settings_id()
        self.config.backup_cloud_id = ""
        self.config.save(self.data_dir.settings_path)
        result = self.service.run(DAY)
        self.assertTrue(result.ok, result.errors)
        self.assertIn("übernommen", " ".join(result.warnings))
        self.assertEqual(self.settings_id(), cloud_id)

    def test_foreign_files_without_marker_are_refused_on_first_use(self):
        self.cloud.mkdir(parents=True)
        (self.cloud / "irgendwas.txt").write_text("x", encoding="utf-8")
        self.assertIn("enthält schon Dateien", self.cloud_error())
        self.assertFalse(self.marker.exists())
        self.assertIsNone(self.cloud_error(adopt=True))
        self.assertEqual(self.marker.read_text(encoding="utf-8").strip(), self.settings_id())

    def test_empty_folder_is_fine_on_first_use(self):
        self.cloud.mkdir(parents=True)
        self.assertIsNone(self.cloud_error())
        self.assertTrue(self.marker.is_file())

    @unittest.skipUnless(os.name == "nt" and unused_drive(), "braucht einen freien Laufwerksbuchstaben")
    def test_missing_drive_is_refused_even_with_adopt(self):
        self.service.run(DAY)
        self.config.backup_cloud_dir = unused_drive() + "My Drive\\backups\\fin"
        service = BackupService(self.data_dir, self.config, self.keys)
        for adopt in (False, True):
            error = service.run(DAY, adopt_cloud=adopt).targets[1].error
            self.assertIn("Laufwerk", error)
            self.assertIn("nichts angelegt", error)

    def test_verify_reports_a_foreign_folder(self):
        self.service.run(DAY)
        self.assertTrue(BackupVerifier(self.service).verify().ok)
        self.marker.write_text(OTHER_ID + "\n", encoding="utf-8")
        report = BackupVerifier(self.service).verify()
        self.assertFalse(report.ok)
        self.assertIn("passt nicht", " ".join(report.problems))


class CloudIdConfigTest(TempDirTestCase):
    def test_round_trip_and_validation(self):
        c = Config(backup_cloud_dir=str(self.tmp / "c"), backup_cloud_id=OTHER_ID)
        path = self.tmp / "s.toml"
        c.save(path)
        self.assertEqual(Config.load(path), c)
        for bad in ("abc", OTHER_ID.upper(), OTHER_ID + "0", 5):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                Config.from_dict({"backup": {"cloud_id": bad}})

    def test_another_cloud_dir_forgets_the_id(self):
        c = Config(backup_cloud_dir=str(self.tmp / "c"), backup_cloud_id=OTHER_ID)
        c.set_cloud_dir(str(self.tmp / "c"))
        self.assertEqual(c.backup_cloud_id, OTHER_ID, "the same folder keeps its id")
        c.set_cloud_dir(str(self.tmp / "anders"))
        self.assertEqual(c.backup_cloud_id, "")


if __name__ == "__main__":
    unittest.main()
