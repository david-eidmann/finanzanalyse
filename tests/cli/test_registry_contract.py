"""The module contract of docs/modules.md: manifests are discovered, a module replaces only its
own commands, a module that cannot be loaded is isolated, command options are not eaten by the
global options."""
import importlib
import io
import sys
import unittest

from finanzanalyse.cli.command_registry import CommandRegistry
from finanzanalyse.cli.command_spec import CommandSpec
from finanzanalyse.cli.main import Cli
from finanzanalyse.cli.output import Output
from finanzanalyse.core.errors import ModuleBroken
from support.cli_case import CliCase
from support.echo_command import EchoCommand
from support.fake_keyring import FakeKeyring
from support.scratch_dirs import TempDirTestCase

ECHO = "support.echo_command:EchoCommand"


class InventedPackageCase(TempDirTestCase):
    """an importable package 'erfundenes_paket' in the temp dir, with modules written per test"""
    PACKAGE = "erfundenes_paket"

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(self.tmp))
        self.module("__init__", "")

    def tearDown(self):
        sys.path.remove(str(self.tmp))
        for name in [n for n in sys.modules if n.split(".")[0] == self.PACKAGE]:
            del sys.modules[name]
        importlib.invalidate_caches()
        super().tearDown()

    def module(self, dotted: str, text: str) -> None:
        path = self.tmp / self.PACKAGE / (dotted.replace(".", "/") + ".py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def manifest(self, module: str, *paths: str) -> None:
        self.module(f"{module}.__init__", "")
        entries = [(p, f"{self.PACKAGE}.{module}.commands.x:X", "Hilfe") for p in paths]
        self.module(f"{module}.cli_commands", f"COMMANDS = {entries!r}\n")


class ManifestDiscoveryTest(InventedPackageCase):
    def registry(self) -> CommandRegistry:
        return CommandRegistry([
            CommandSpec("init", f"{self.PACKAGE}.cli.commands.init_command:InitCommand", "h"),
            CommandSpec("depot list", f"{self.PACKAGE}.depot.commands.old:Old", "h"),
        ])

    def test_manifest_adds_commands_and_replaces_its_own_preregistered_one(self):
        self.manifest("depot", "depot show", "depot list")
        self.module("ohne_manifest.__init__", "")
        reg = self.registry()
        reg.discover(self.PACKAGE)
        self.assertEqual(reg.match(["depot", "show", "x"])[0].origin, "depot")
        self.assertEqual(reg.match(["depot", "list"])[0].target, f"{self.PACKAGE}.depot.commands.x:X")
        self.assertEqual(reg.match(["init"])[0].origin, "core")

    def broken_reason(self, registry, module):
        return dict(registry.broken_modules()).get(module, "")

    def test_two_modules_cannot_claim_the_same_command(self):
        self.manifest("analyse", "bericht")
        self.manifest("banking", "bericht", "banking extra")
        reg = self.registry()
        reg.discover(self.PACKAGE)
        # iter_modules goes alphabetically: analyse keeps it, banking is reported and gets nothing
        self.assertEqual(reg.match(["bericht"])[0].origin, "analyse")
        self.assertIn("bericht", self.broken_reason(reg, "banking"))
        self.assertIsNone(reg.match(["banking", "extra"])[0], "all or nothing per manifest")

    def test_module_cannot_replace_a_core_command(self):
        self.manifest("banking", "init")
        reg = self.registry()
        reg.discover(self.PACKAGE)
        self.assertIn("nur eigene", self.broken_reason(reg, "banking"))
        self.assertEqual(reg.match(["init"])[0].origin, "core")

    def test_module_command_cannot_shadow_a_group(self):
        self.manifest("banking", "depot")  # 'depot list' exists: depot is a group
        reg = self.registry()
        reg.discover(self.PACKAGE)
        self.assertIn("Gruppe", self.broken_reason(reg, "banking"))

    def test_broken_modules_are_isolated(self):
        """half-written modules of parallel workers: every kind of failure stays in its module"""
        self.manifest("gut", "gut zeigen")
        self.module("syntax.__init__", "")
        self.module("syntax.cli_commands", "COMMANDS = [(\n")
        self.module("importfehler.__init__", "")
        self.module("importfehler.cli_commands", "import gibt_es_nicht_xyz\nCOMMANDS = []\n")
        self.module("init_kaputt.__init__", "raise RuntimeError('halb geschrieben')\n")
        self.module("init_kaputt.cli_commands", "COMMANDS = []\n")
        self.module("eintrag.__init__", "")
        self.module("eintrag.cli_commands", "COMMANDS = [('nur zwei', 'x:Y')]\n")
        reg = self.registry()
        reg.discover(self.PACKAGE)
        broken = dict(reg.broken_modules())
        self.assertEqual(sorted(broken), ["eintrag", "importfehler", "init_kaputt", "syntax"])
        self.assertIn("SyntaxError", broken["syntax"])
        self.assertIn("gibt_es_nicht_xyz", broken["importfehler"])
        self.assertIn("halb geschrieben", broken["init_kaputt"])
        self.assertIn("ValueError", broken["eintrag"])
        self.assertEqual(reg.match(["gut", "zeigen"])[0].origin, "gut")
        self.assertEqual(reg.match(["init"])[0].origin, "core")

    def test_preregistered_command_of_a_broken_module_names_the_module(self):
        self.module("depot.__init__", "")
        self.module("depot.cli_commands", "COMMANDS = [(\n")
        reg = self.registry()
        reg.discover(self.PACKAGE)
        with self.assertRaisesRegex(ModuleBroken, "Modul depot .*SyntaxError"):
            reg.load(reg.match(["depot", "list"])[0])


class BrokenModuleCliTest(InventedPackageCase, CliCase):
    """the real registry (core table and the real modules) plus a broken invented module, run
    through the CLI: init and backup keep working (the invented package lives in the temp dir,
    nothing is written below src/)"""
    FAKE = "kaputt"

    def setUp(self):
        super().setUp()
        self.module(f"{self.FAKE}.__init__", "")
        self.module(f"{self.FAKE}.cli_commands",
                    f"COMMANDS = [('kaputt zeigen', '{self.PACKAGE}.{self.FAKE}.x:X', 'h')\n")

    def test_core_commands_survive_a_broken_module(self):
        registry = CommandRegistry.default()
        registry.add(CommandSpec("kaputt alt", f"{self.PACKAGE}.{self.FAKE}.commands.y:Y", "h"))
        registry.discover(self.PACKAGE)
        # (a real module half-written by a parallel worker may be listed as well)
        self.assertIn(f"{self.PACKAGE}.{self.FAKE}", registry.broken)

        code, out, err = self.finanz("init", registry=registry)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err.count(f"Modul {self.FAKE} lässt sich nicht laden (SyntaxError"), 1, err)
        self.assertNotIn("Traceback", err)

        code, out, err = self.finanz("backup", "run", registry=registry)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Sicherung", out)
        log = (self.tmp / "daten" / "finanzanalyse.log").read_text(encoding="utf-8")
        self.assertIn(f"module {self.PACKAGE}.{self.FAKE} not loaded", log)
        self.assertIn("SyntaxError", log)

        code, _, err = self.finanz("kaputt", "alt", registry=registry)
        self.assertEqual(code, 1)
        self.assertIn(f"das Modul {self.FAKE} lässt sich nicht laden", err)

        code, _, err = self.finanz("kaputt", "zeigen", registry=registry)
        self.assertEqual(code, 2)
        self.assertIn("Modul, das sich gerade nicht laden lässt", err)


class GlobalOptionsTest(TempDirTestCase):
    def run_echo(self, *argv):
        EchoCommand.seen = {}
        cli = Cli(Output(io.StringIO(), io.StringIO()), key_backend=FakeKeyring(),
                  registry=CommandRegistry([CommandSpec("echo", ECHO, "h")]))
        code = cli.run(["--data-dir", str(self.tmp / "daten"), *argv])
        return code, EchoCommand.seen

    def test_command_options_resembling_global_ones_reach_the_command(self):
        code, seen = self.run_echo("echo", "--data", "x.csv", "--verb", "kaufen", "a", "b")
        self.assertEqual(code, 0)
        self.assertEqual(seen, {"data": "x.csv", "verb": "kaufen", "words": ["a", "b"]})

    def test_global_options_may_stand_behind_the_command(self):
        code, seen = self.run_echo("echo", "a", "-v", "--data-dir", str(self.tmp / "anders"))
        self.assertEqual(code, 0)
        self.assertEqual(seen["words"], ["a"])
        self.assertFalse((self.tmp / "anders").exists(), "a command without init creates nothing")


if __name__ == "__main__":
    unittest.main()
