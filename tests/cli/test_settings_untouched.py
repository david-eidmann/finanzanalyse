"""settings.toml belongs to Gunnar: the program creates it on the first init and never writes it
again; what it remembers lives in state.toml (cloud_id, with the one-time takeover of an old line)."""
from finanzanalyse.core.config import Config
from finanzanalyse.core.machine_state import MachineState
from support.cli_case import CliCase

OLD_ID = "0123456789abcdef0123456789abcdef"


class SettingsUntouchedTest(CliCase):
    @property
    def settings(self):
        return self.data / "settings.toml"

    def state(self):
        return MachineState(self.data / "state.toml")

    def test_first_init_creates_the_template_without_cloud_id(self):
        self.assertEqual(self.finanz("init", "--cloud-dir", str(self.cloud))[0], 0)
        text = self.settings.read_text(encoding="utf-8")
        self.assertNotIn("cloud_id", text)
        self.assertEqual(Config.load(self.settings).backup_cloud_dir, str(self.cloud))

    def test_cloud_dir_on_existing_settings_prints_the_line_and_changes_nothing(self):
        self.finanz("init")
        self.settings.write_bytes(self.settings.read_bytes() + b"# mein eigener Kommentar\r\n")
        before = self.settings.read_bytes()
        code, out, err = self.finanz("init", "--cloud-dir", str(self.cloud))
        self.assertEqual(code, 1)
        self.assertIn("cloud_dir = ", out)
        self.assertIn("das Programm ändert sie nicht", out)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_cloud_dir_equal_to_the_configured_one_is_fine(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        before = self.settings.read_bytes()
        self.assertEqual(self.finanz("init", "--cloud-dir", str(self.cloud))[0], 0)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_backup_run_writes_state_only_and_never_settings(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        self.finanz("backup", "key", "create")
        before = self.settings.read_bytes()
        self.assertEqual(self.finanz("backup", "run")[0], 0)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertRegex(self.state().get("backup", "cloud_id"), r"^[0-9a-f]{32}$")

    def test_another_cloud_dir_edited_into_settings_is_learnt_anew(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        self.finanz("backup", "key", "create")
        self.finanz("backup", "run")
        first = self.state().get("backup", "cloud_id")
        other = self.tmp / "cloud" / "zweiter"
        text = self.settings.read_text(encoding="utf-8").replace(
            Config.load(self.settings).backup_cloud_dir.replace("\\", "\\\\"),
            str(other).replace("\\", "\\\\"))
        self.settings.write_text(text, encoding="utf-8")
        code, out, err = self.finanz("backup", "run")
        self.assertEqual(code, 0, out + err)
        self.assertNotEqual(self.state().get("backup", "cloud_id"), first)

    def test_old_cloud_id_line_is_taken_over_by_every_command_once(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        self.finanz("backup", "key", "create")
        self.cloud.mkdir(parents=True)
        (self.cloud / "cloud_id.txt").write_text(OLD_ID + "\n", encoding="utf-8")
        text = self.settings.read_text(encoding="utf-8").replace("[backup]", f'[backup]\ncloud_id = "{OLD_ID}"', 1)
        self.settings.write_text(text, encoding="utf-8")
        before = self.settings.read_bytes()
        code, out, err = self.finanz("init")  # any command that opens the database
        self.assertEqual(code, 0, out + err)
        self.assertIn("du kannst sie löschen", out)
        self.assertEqual(self.state().get("backup", "cloud_id"), OLD_ID)
        code, out, err = self.finanz("backup", "run")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("du kannst sie löschen", out, "told once")
        self.assertEqual(self.finanz("backup", "verify")[0], 0)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_old_line_conflicting_with_state_names_both_files(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        self.finanz("backup", "key", "create")
        MachineState(self.data / "state.toml").update("backup", cloud_id="f" * 32,
                                                      cloud_dir=str(self.cloud))
        text = self.settings.read_text(encoding="utf-8").replace("[backup]", f'[backup]\ncloud_id = "{OLD_ID}"', 1)
        self.settings.write_text(text, encoding="utf-8")
        code, out, err = self.finanz("backup", "run")
        self.assertEqual(code, 1)
        self.assertIn("settings.toml", out + err)
        self.assertIn("state.toml", out + err)
