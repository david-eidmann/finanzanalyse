"""The module contract of docs/modules.md: manifests are discovered, a module replaces only its
own commands, command options are not eaten by the global options."""
import importlib
import io
import sys
import unittest

from finanzanalyse.cli.command_registry import CommandRegistry
from finanzanalyse.cli.command_spec import CommandSpec
from finanzanalyse.cli.main import Cli
from finanzanalyse.cli.output import Output
from finanzanalyse.core.errors import FinanzError
from support.echo_command import EchoCommand
from support.fake_keyring import FakeKeyring
from support.temp_dirs import TempDirTestCase

ECHO = "support.echo_command:EchoCommand"


class ManifestDiscoveryTest(TempDirTestCase):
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

    def test_two_modules_cannot_claim_the_same_command(self):
        self.manifest("analyse", "bericht")
        self.manifest("banking", "bericht")
        with self.assertRaisesRegex(FinanzError, "bericht"):
            self.registry().discover(self.PACKAGE)

    def test_module_cannot_replace_a_core_command(self):
        self.manifest("banking", "init")
        with self.assertRaisesRegex(FinanzError, "nur eigene"):
            self.registry().discover(self.PACKAGE)

    def test_module_command_cannot_shadow_a_group(self):
        self.manifest("banking", "depot")  # 'depot list' exists: depot is a group
        with self.assertRaisesRegex(FinanzError, "Gruppe"):
            self.registry().discover(self.PACKAGE)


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
