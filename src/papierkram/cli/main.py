"""Entry point of 'papierkram' (also installed as the alias 'finanz': same function, same texts). Global options (--data-dir, -v/--verbose, -h/--help) may stand
anywhere and are therefore reserved: a command cannot define options with these names. The leading
words select a command from the registry, which is imported only then and parses the rest.
A module that cannot be loaded is announced once per call (stderr) and logged; the other
commands run normally (see CommandRegistry)."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from ..core.data_dir import DataDir
from ..core.errors import CommandNotImplemented, UserError
from ..core.log_setup import LogSetup
from .command_registry import CommandRegistry
from .output import Output

log = logging.getLogger("papierkram.cli")

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_NOT_IMPLEMENTED = 0, 1, 2, 3


class Cli:
    PROG = "papierkram"   # name in usage lines and hints, also when started through the alias 'finanz'

    def __init__(self, output: Output | None = None, key_backend=None,
                 registry: CommandRegistry | None = None, migrations_dir: Path | None = None):
        self.output = output or Output()
        self.key_backend = key_backend
        self.registry = registry or CommandRegistry.default()
        self.migrations_dir = migrations_dir  # None = the shipped db/migrations (tests inject their own)

    def global_parser(self) -> argparse.ArgumentParser:
        # no abbreviations: '--data' or '--verb' of a command must not be eaten as a global option
        p = argparse.ArgumentParser(prog=self.PROG, add_help=False, allow_abbrev=False)
        p.add_argument("--data-dir", help=f"Datenverzeichnis (sonst {DataDir.ENV_VAR} oder <Repo>/daten)")
        p.add_argument("-v", "--verbose", action="store_true", help="mehr Meldungen auf der Konsole")
        p.add_argument("-h", "--help", action="store_true")
        return p

    def run(self, argv: list[str]) -> int:
        gargs, rest = self.global_parser().parse_known_args(argv)
        for name, reason in self.registry.broken_modules():
            self.output.alert(f"Modul {name} lässt sich nicht laden ({reason}) - seine Kommandos "
                              "fehlen, alle anderen funktionieren.")
        spec, remaining = self.registry.match(rest)
        if spec is None:
            return self._overview(rest, gargs.help)
        if gargs.help:
            remaining = ["--help", *remaining]
        try:
            command = self.registry.load(spec)
        except CommandNotImplemented as e:
            self.output.error(str(e))
            return EXIT_NOT_IMPLEMENTED
        except UserError as e:  # ModuleBroken
            self.output.error(str(e))
            return EXIT_ERROR
        parser = argparse.ArgumentParser(prog=f"{self.PROG} {spec.path}", description=spec.help)
        command.configure(parser)
        args = parser.parse_args(remaining)  # exits with 2 and a usage line on bad input
        return self._execute(command, args, gargs)

    def _execute(self, command, args, gargs) -> int:
        from ..app_context import AppContext  # the context pulls in db and backup
        try:
            data_dir = DataDir.resolve(gargs.data_dir)
            LogSetup.configure(data_dir.log_path if data_dir.root.is_dir() else None, gargs.verbose)
            self._log_broken_modules()
            extra = {} if self.migrations_dir is None else {"migrations_dir": self.migrations_dir}
            ctx = AppContext(data_dir, self.output, key_backend=self.key_backend, **extra)
        except UserError as e:
            self.output.error(str(e))
            return EXIT_ERROR
        try:
            if command.requires_init:
                data_dir.require_initialized()
            log.info("command %s %s", type(command).__name__, vars(args))
            code = command.run(args, ctx)
            return EXIT_OK if code is None else int(code)
        except UserError as e:
            log.warning("%s failed: %s", type(command).__name__, e)
            self.output.error(str(e))
            return EXIT_ERROR
        finally:
            ctx.close()
            LogSetup.reset()

    def _log_broken_modules(self) -> None:
        for package, error in self.registry.broken.items():
            log.warning("module %s not loaded, its commands are unavailable: %s", package,
                        self.registry.reason(error), exc_info=(type(error), error, error.__traceback__))

    def _overview(self, tokens: list[str], asked: bool) -> int:
        prefix = tuple(t for t in tokens if not t.startswith("-"))
        children = self.registry.children(prefix)
        if prefix and not children:
            hint = (" (oder es gehört zu einem Modul, das sich gerade nicht laden lässt, siehe oben)"
                    if self.registry.broken else "")
            self.output.error(f"Unbekanntes Kommando '{self.PROG} {' '.join(prefix)}' - '{self.PROG} --help' "
                              f"zeigt alle{hint}.")
            return EXIT_USAGE
        title = f"{self.PROG} {' '.join(prefix)}".strip()
        self.output.line(f"{title} - Kommandos:")
        width = max(len(s.path) for s in children)
        for s in children:
            self.output.line(f"  {s.path.ljust(width)}  {s.help}")
        self.output.line(f"Globale Optionen: --data-dir PFAD, -v. Hilfe zu einem Kommando: {self.PROG} <kommando> --help")
        return EXIT_OK if asked or not prefix else EXIT_USAGE


def main(argv: list[str] | None = None) -> int:
    return Cli().run(sys.argv[1:] if argv is None else argv)


if __name__ == "__main__":
    sys.exit(main())
