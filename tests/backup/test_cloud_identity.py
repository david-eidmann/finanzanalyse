"""The cloud folder's identity (cloud_id.txt + state.toml [backup] cloud_id): a backup run never starts a
fresh backup folder on a wrong or empty volume under the configured path."""
import datetime
import os
import shutil
import unittest

from finanzanalyse.backup.backup_service import BackupService
from finanzanalyse.backup.backup_verifier import BackupVerifier
from finanzanalyse.core.config import Config
from finanzanalyse.backup.cloud_identity import CloudIdentity
from finanzanalyse.core.errors import BackupError, ConfigError
from finanzanalyse.core.machine_state import MachineState
from support.backup_fixture import BackupFixture
from support.drives import unused_drive
from support.scratch_dirs import TempDirTestCase

DAY = datetime.date(2026, 3, 15)
NL, Q = chr(10), chr(34)
OTHER_ID = "0123456789abcdef0123456789abcdef"


class CloudIdentityTest(BackupFixture):
    @property
    def marker(self):
        return self.cloud / "cloud_id.txt"

    def settings_id(self):
        """the id as state.toml holds it"""
        return MachineState(self.data_dir.state_path).get("backup", "cloud_id", "")

    def settings_bytes(self):
        return self.data_dir.settings_path.read_bytes()

    def cloud_error(self, adopt=False):
        result = self.service.run(DAY, adopt_cloud=adopt)
        self.assertIsNone(result.targets[0].error, "the local backup never depends on the cloud")
        return result.targets[1].error

    def test_first_run_marks_the_folder_and_remembers_the_id(self):
        self.assertIsNone(self.cloud_error())
        cloud_id = self.marker.read_text(encoding="utf-8").strip()
        self.assertRegex(cloud_id, r"^[0-9a-f]{32}$")
        self.assertEqual(self.settings_id(), cloud_id)
        day_copy = MachineState(self.data_dir.backups / "state-2026-03-15.toml")
        self.assertEqual(day_copy.get("backup", "cloud_id"), cloud_id, "the day's state copy has the id already")
        self.assertNotIn("cloud_id", self.data_dir.settings_path.read_text(encoding="utf-8"))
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
        self.data_dir.state_path.unlink()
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
    def test_legacy_line_is_parsed_and_validated(self):
        c = Config.from_dict({"backup": {"cloud_id": OTHER_ID}})
        self.assertEqual(c.backup_legacy_cloud_id, OTHER_ID)
        for bad in ("abc", OTHER_ID.upper(), OTHER_ID + "0", 5):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                Config.from_dict({"backup": {"cloud_id": bad}})

    def test_template_has_no_cloud_id_and_is_never_overwritten(self):
        path = self.tmp / "s.toml"
        Config(backup_cloud_dir=str(self.tmp / "c")).save(path)
        self.assertNotIn("cloud_id", path.read_text(encoding="utf-8"))
        with self.assertRaises(ConfigError):
            Config().save(path)

    def test_absolute_cloud_dir(self):
        self.assertEqual(Config.absolute_cloud_dir("  "), "")
        self.assertTrue(os.path.isabs(Config.absolute_cloud_dir("rel")))


class LegacyCloudIdTransitionTest(BackupFixture):
    """older installations keep [backup] cloud_id in settings.toml"""

    def add_legacy_line(self, cloud_id=OTHER_ID):
        text = self.data_dir.settings_path.read_text(encoding="utf-8")
        self.data_dir.settings_path.write_text(
            text.replace("[backup]"+NL, f"[backup]"+NL+f"cloud_id = {Q}{cloud_id}{Q}  # mein Kommentar"+NL, 1),
            encoding="utf-8", newline="")
        self.config = Config.load(self.data_dir.settings_path)
        self.service = BackupService(self.data_dir, self.config, self.keys)

    def make_existing_cloud(self):
        """a cloud folder whose marker carries OTHER_ID, as the live installation has"""
        self.cloud.mkdir(parents=True)
        (self.cloud / "cloud_id.txt").write_text(OTHER_ID + "\n", encoding="utf-8")

    def test_legacy_id_is_taken_over_once_and_settings_stay_untouched(self):
        self.make_existing_cloud()
        self.add_legacy_line()
        before = self.data_dir.settings_path.read_bytes()
        result = self.service.run(DAY)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(MachineState(self.data_dir.state_path).get("backup", "cloud_id"), OTHER_ID)
        self.assertEqual(self.data_dir.settings_path.read_bytes(), before)
        self.assertIn("du kannst sie löschen", " ".join(result.warnings))
        self.assertTrue((self.cloud / "db" / "state-2026-03-15.toml.age").is_file())
        again = self.service.run(DAY)
        self.assertNotIn("löschen", " ".join(again.warnings), "told once")

    def test_settle_works_without_a_backup_run(self):
        self.add_legacy_line()
        notes = self.service.identity.settle()
        self.assertEqual(len(notes), 1)
        self.assertEqual(self.service.identity.settle(), [])
        self.assertEqual(MachineState(self.data_dir.state_path).get("backup", "cloud_id"), OTHER_ID)

    def test_verify_uses_the_legacy_id(self):
        self.make_existing_cloud()
        self.add_legacy_line()
        self.service.run(DAY)
        self.assertTrue(BackupVerifier(self.service).verify().ok)

    def test_two_different_ids_are_an_error_naming_both_files(self):
        self.add_legacy_line()
        MachineState(self.data_dir.state_path).update("backup", cloud_id="f" * 32,
                                                      cloud_dir=self.config.backup_cloud_dir)
        with self.assertRaises(BackupError) as cm:
            self.service.identity.settle()
        self.assertIn("settings.toml", str(cm.exception))
        self.assertIn("state.toml", str(cm.exception))

    def test_same_id_in_both_is_fine_and_a_later_new_id_ignores_the_old_line(self):
        self.make_existing_cloud()
        self.add_legacy_line()
        self.service.run(DAY)
        self.marker = self.cloud / "cloud_id.txt"
        self.marker.write_text("e" * 32 + "\n", encoding="utf-8")
        result = self.service.run(DAY, adopt_cloud=True)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(MachineState(self.data_dir.state_path).get("backup", "cloud_id"), "e" * 32)
        self.assertTrue(self.service.run(DAY).ok, "the old settings line stays harmless")

    def test_another_cloud_dir_in_settings_learns_a_new_id(self):
        self.make_existing_cloud()
        self.add_legacy_line()
        self.service.run(DAY)
        other = self.tmp / "cloud" / "zweiter"
        self.config.backup_cloud_dir = str(other)
        service = BackupService(self.data_dir, self.config, self.keys)
        self.assertEqual(service.identity.cloud_id, "")
        self.assertTrue(service.run(DAY).ok)
        new_id = (other / "cloud_id.txt").read_text(encoding="utf-8").strip()
        self.assertNotEqual(new_id, OTHER_ID)
        self.assertEqual(MachineState(self.data_dir.state_path).get("backup", "cloud_id"), new_id)

    def test_malformed_stored_id_is_an_error(self):
        MachineState(self.data_dir.state_path).update("backup", cloud_id="kaputt")
        with self.assertRaises(BackupError):
            CloudIdentity(self.service.layout, self.config, MachineState(self.data_dir.state_path),
                          self.data_dir.settings_path).cloud_id


if __name__ == "__main__":
    unittest.main()
