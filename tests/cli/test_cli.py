import io
import sys
import unittest
from unittest import mock

from finanzanalyse.cli.command_registry import CommandRegistry
from finanzanalyse.cli.command_spec import CommandSpec
from finanzanalyse.cli.command_table import COMMANDS
from finanzanalyse.cli.main import EXIT_NOT_IMPLEMENTED, EXIT_USAGE, Cli
from finanzanalyse.cli.output import Output
from finanzanalyse.core.config import Config
from finanzanalyse.core.errors import CommandNotImplemented, FinanzError
from support.fake_keyring import FakeKeyring
from support.temp_dirs import TempDirTestCase


class CliSmokeTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.keyring = FakeKeyring()
        self.data = self.tmp / "daten"
        self.cloud = self.tmp / "cloud" / "fin"

    def finanz(self, *argv, stdin=None, registry=None):
        out, err = io.StringIO(), io.StringIO()
        cli = Cli(Output(out, err), key_backend=self.keyring, registry=registry)
        with mock.patch.object(sys, "stdin", stdin or io.StringIO("")):
            code = cli.run(["--data-dir", str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_overview_lists_all_registered_commands(self):
        code, out, _ = self.finanz("--help")
        self.assertEqual(code, 0)
        for path, _target, _help in COMMANDS:
            self.assertIn(path, out)
        code, out, _ = self.finanz("backup")
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("backup verify", out)
        self.assertNotIn("categorize", out)

    def test_unknown_and_not_implemented(self):
        code, _, err = self.finanz("gibtsnicht")
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("Unbekanntes Kommando", err)
        # pre-registered commands whose module or class is not written yet - with invented names,
        # so the test does not depend on which modules exist (they arrive in parallel)
        registry = CommandRegistry([
            CommandSpec("kommt noch", "finanzanalyse.gibtsnicht.commands.x_command:XCommand", "h"),
            CommandSpec("halb", "finanzanalyse.cli.output:GibtsNichtCommand", "h")])
        for argv in (["kommt", "noch", "x.csv"], ["halb"]):
            with self.subTest(argv=argv):
                code, _, err = self.finanz(*argv, registry=registry)
                self.assertEqual(code, EXIT_NOT_IMPLEMENTED)
                self.assertIn("noch nicht implementiert", err)
                self.assertNotIn("Traceback", err)

    def test_commands_need_init(self):
        code, _, err = self.finanz("backup", "run")
        self.assertEqual(code, 1)
        self.assertIn("finanz init", err)
        self.assertFalse(self.data.exists(), "a failing command must not create the data dir")

    def test_init_backup_verify_restore(self):
        code, out, _ = self.finanz("init", "--cloud-dir", str(self.cloud))
        self.assertEqual(code, 0, out)
        self.assertIn("angelegt", out)
        self.assertEqual(Config.load(self.data / "settings.toml").backup_cloud_dir, str(self.cloud))
        code, out, _ = self.finanz("init")
        self.assertIn("aktuell", out)

        code, out, err = self.finanz("backup", "run")
        self.assertEqual(code, 1, "no key yet -> cloud target fails")
        self.assertIn("Kein Sicherungsschlüssel", out)

        code, out, _ = self.finanz("backup", "key", "create")
        self.assertEqual(code, 0)
        identity = next(line for line in out.splitlines() if line.startswith("AGE-SECRET-KEY-1"))
        code, out, _ = self.finanz("backup", "key", "show", "--public")
        self.assertTrue(out.startswith("age1"))

        self.assertEqual(self.finanz("backup", "run")[0], 0)
        code, out, err = self.finanz("backup", "verify", "--full")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.finanz("backup", "restore")
        self.assertEqual(code, 0, out + err)
        self.assertIn("before-restore", out)

        # a new machine: key from the password manager, then restore from the cloud
        self.data = self.tmp / "neu"
        self.keyring = FakeKeyring()
        code, out, err = self.finanz("backup", "key", "import", stdin=io.StringIO(identity + "\n"))
        self.assertEqual(code, 0, err)
        code, out, err = self.finanz("backup", "restore", "--source", "cloud", "--cloud-dir",
                                     str(self.cloud), "--settings", "--bank")
        self.assertEqual(code, 0, out + err)
        self.assertTrue((self.data / "finanz.db").is_file())
        self.assertEqual(self.finanz("backup", "run")[0], 0)

    def test_bad_arguments_exit_2(self):
        self.finanz("init")
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as cm:
            self.finanz("backup", "restore", "--source", "irgendwo")
        self.assertEqual(cm.exception.code, 2)
        code, _, err = self.finanz("backup", "restore", "--date", "15.03.2026")
        self.assertEqual(code, 1)
        self.assertIn("JJJJ-MM-TT", err)


class RegistryTest(TempDirTestCase):
    def test_match_longest_path(self):
        reg = CommandRegistry([CommandSpec("backup run", "a:B", "h"), CommandSpec("init", "a:I", "h")])
        spec, rest = reg.match(["backup", "run", "--x"])
        self.assertEqual((spec.path, rest), ("backup run", ["--x"]))
        self.assertEqual(reg.match(["backup"])[0], None)

    def test_command_and_group_collide(self):
        reg = CommandRegistry([CommandSpec("akten sync", "a:B", "h")])
        with self.assertRaises(FinanzError):
            reg.add(CommandSpec("akten", "a:C", "h"))

    def test_lazy_load_errors(self):
        reg = CommandRegistry()
        with self.assertRaisesRegex(CommandNotImplemented, "noch nicht implementiert"):
            reg.load(CommandSpec("x", "finanzanalyse.gibtsnicht.commands.x:X", "h"))
        with self.assertRaisesRegex(CommandNotImplemented, "Klasse"):
            reg.load(CommandSpec("x", "finanzanalyse.cli.output:Gibtsnicht", "h"))
        with self.assertRaises(TypeError):
            reg.load(CommandSpec("x", "finanzanalyse.cli.output:Output", "h"))
        # a module that exists but has a broken import is a bug -> real traceback
        (self.tmp / "kaputtes_modul.py").write_text("import gibt_es_nicht_xyz\n", encoding="utf-8")
        sys.path.insert(0, str(self.tmp))
        try:
            with self.assertRaises(ModuleNotFoundError):
                reg.load(CommandSpec("x", "kaputtes_modul:X", "h"))
        finally:
            sys.path.remove(str(self.tmp))
            sys.modules.pop("kaputtes_modul", None)

    def test_every_preregistered_core_command_loads(self):
        reg = CommandRegistry.default()
        for spec in reg.specs.values():
            if spec.module.startswith(("finanzanalyse.cli.", "finanzanalyse.backup.")):
                with self.subTest(spec=spec.path):
                    reg.load(spec)


if __name__ == "__main__":
    unittest.main()
