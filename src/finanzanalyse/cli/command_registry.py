"""Command lookup. Entries come from cli/command_table.py and from every module that ships a
<module>/cli_commands.py with COMMANDS = [(path, "module:Class", help), ...]; a module entry
with the same path replaces the entry pre-registered for that module (never a command of the
core or of another module). Command classes are imported only when called; a module that does not exist yet yields CommandNotImplemented, not a traceback.

Modules are written in parallel and can be half-finished: a module whose package or manifest
cannot be loaded (syntax error, failing import, bad entry, a claim on a foreign command) is
isolated - none of its manifest entries are registered, the failure is kept in `broken`
(the CLI warns once per call), its pre-registered commands answer with ModuleBroken, and every
other command - above all init and backup - keeps working."""
from __future__ import annotations

import importlib
import importlib.util
import logging
import pkgutil

from ..core.errors import CommandNotImplemented, FinanzError, ModuleBroken
from .command import Command
from .command_spec import CommandSpec

log = logging.getLogger("finanzanalyse.cli.registry")

PACKAGE = "finanzanalyse"
MANIFEST = "cli_commands"


class CommandRegistry:
    def __init__(self, specs: list[CommandSpec] | None = None):
        self.specs: dict[tuple[str, ...], CommandSpec] = {}
        # package of a module that could not be loaded ('finanzanalyse.banking') -> its error;
        # not logged here: logging is set up only after the registry (the CLI logs and warns)
        self.broken: dict[str, Exception] = {}
        for spec in specs or []:
            self.add(spec)

    @classmethod
    def default(cls) -> "CommandRegistry":
        from .command_table import COMMANDS
        registry = cls([CommandSpec(p, t, h) for p, t, h in COMMANDS])
        registry.discover()
        return registry

    def add(self, spec: CommandSpec) -> None:
        words = spec.words
        if not words or ":" not in spec.target:
            raise FinanzError(f"Kommando {spec.path!r} -> {spec.target!r}: Pfad und 'modul:Klasse' nötig")
        for other in self.specs:
            if other != words and (other[:len(words)] == words or words[:len(other)] == other):
                raise FinanzError(f"Kommando '{spec.path}' kollidiert mit '{' '.join(other)}' "
                                  "(ein Kommando kann nicht zugleich Gruppe sein)")
        existing = self.specs.get(words)
        if (existing is not None and spec.origin != "core"
                and not existing.module.startswith(f"{spec.package}.{spec.origin}.")):
            # a module manifest replaces its own pre-registered entry - never the command of
            # the core or of another module (the order of discovery would decide who wins)
            raise FinanzError(f"Kommando '{spec.path}' gehört schon {existing.module} - das Modul "
                              f"{spec.origin} darf nur eigene Kommandos ersetzen")
        self.specs[words] = spec

    def discover(self, package_name: str = PACKAGE) -> None:
        """read <module>/cli_commands.py of every subpackage (small files, imported eagerly);
        a module that fails is recorded in self.broken instead of stopping the others"""
        package = importlib.import_module(package_name)
        for info in pkgutil.iter_modules(package.__path__):
            if info.ispkg:
                self._discover_module(package_name, info.name)

    def _discover_module(self, package_name: str, module: str) -> None:
        before = dict(self.specs)
        try:
            name = f"{package_name}.{module}.{MANIFEST}"
            if importlib.util.find_spec(name) is None:  # imports the module's __init__.py
                return
            manifest = importlib.import_module(name)
            for path, target, help_text in getattr(manifest, "COMMANDS", []):
                self.add(CommandSpec(path, target, help_text, origin=module, package=package_name))
        except Exception as e:  # noqa: BLE001 - whatever a half-written module raises
            self.specs = before  # all or nothing: no half-registered manifest
            self.broken[f"{package_name}.{module}"] = e

    def broken_modules(self) -> list[tuple[str, str]]:
        """(module name, 'ErrorType: message') of every module that could not be loaded"""
        return [(package.rpartition(".")[2], self.reason(e)) for package, e in self.broken.items()]

    @staticmethod
    def reason(error: Exception) -> str:
        return f"{type(error).__name__}: {error}"

    # --- lookup ------------------------------------------------------------------------
    def match(self, tokens: list[str]) -> tuple[CommandSpec | None, list[str]]:
        """the longest registered path at the start of tokens, and the remaining tokens"""
        for n in range(len(tokens), 0, -1):
            spec = self.specs.get(tuple(tokens[:n]))
            if spec is not None:
                return spec, tokens[n:]
        return None, tokens

    def children(self, prefix: tuple[str, ...]) -> list[CommandSpec]:
        return [s for w, s in sorted(self.specs.items()) if w[:len(prefix)] == prefix and len(w) > len(prefix)]

    def load(self, spec: CommandSpec) -> Command:
        for package, error in self.broken.items():
            if spec.module.startswith(package + "."):
                raise ModuleBroken(
                    f"Gunnar, 'finanz {spec.path}' geht gerade nicht: das Modul "
                    f"{package.rpartition('.')[2]} lässt sich nicht laden ({self.reason(error)}). "
                    "Alle anderen Kommandos funktionieren.")
        try:
            module = importlib.import_module(spec.module)
        except ModuleNotFoundError as e:
            # only a missing module on the way to the target means "not implemented";
            # a missing import inside an existing module is a real bug and propagates
            if e.name and (spec.module == e.name or spec.module.startswith(e.name + ".")):
                log.info("command %s: module %s not there yet", spec.path, e.name)
                raise CommandNotImplemented(
                    f"Gunnar, 'finanz {spec.path}' ist noch nicht implementiert "
                    f"(Modul {spec.module} fehlt noch).") from None
            raise
        cls = getattr(module, spec.class_name, None)
        if cls is None:
            raise CommandNotImplemented(f"Gunnar, 'finanz {spec.path}' ist noch nicht implementiert "
                                        f"(Klasse {spec.class_name} fehlt in {spec.module}).")
        if not (isinstance(cls, type) and issubclass(cls, Command)):
            raise TypeError(f"{spec.target} is not a Command subclass")
        return cls()
