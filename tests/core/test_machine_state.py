"""state.toml: machine-written values, atomic, never mixed with Gunnar's settings.toml."""
import unittest

from finanzanalyse.core.errors import ConfigError
from finanzanalyse.core.machine_state import MachineState
from support.scratch_dirs import TempDirTestCase


class MachineStateTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.path = self.tmp / "state.toml"
        self.state = MachineState(self.path)

    def test_missing_file_reads_as_empty_and_is_not_created_by_reading(self):
        self.assertEqual(self.state.get("backup", "cloud_id", "x"), "x")
        self.assertEqual(self.state.table("backup"), {})
        self.assertFalse(self.path.exists())

    def test_update_round_trip_keeps_other_keys_and_tables(self):
        self.state.update("backup", cloud_id="a" * 32, cloud_dir="C:/x y")
        self.state.update("backup", cloud_dir="D:/z")
        self.state.update("andere", zahl=3)
        fresh = MachineState(self.path)
        self.assertEqual(fresh.table("backup"), {"cloud_id": "a" * 32, "cloud_dir": "D:/z"})
        self.assertEqual(fresh.get("andere", "zahl"), 3)

    def test_none_removes_a_key_and_an_empty_table(self):
        self.state.update("backup", cloud_id="a" * 32)
        self.state.update("backup", cloud_id=None)
        self.assertEqual(self.state.table("backup"), {})
        self.assertNotIn("[backup]", self.path.read_text(encoding="utf-8"))

    def test_no_temp_file_is_left_behind(self):
        self.state.update("backup", cloud_id="a" * 32)
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["state.toml"])

    def test_broken_file_raises_with_the_path(self):
        self.path.write_text("[backup\nkaputt", encoding="utf-8")
        with self.assertRaises(ConfigError) as cm:
            self.state.get("backup", "x")
        self.assertIn("state.toml", str(cm.exception))

    def test_top_level_value_is_refused(self):
        self.path.write_text("x = 1\n", encoding="utf-8")
        with self.assertRaises(ConfigError):
            self.state.table("backup")


if __name__ == "__main__":
    unittest.main()
