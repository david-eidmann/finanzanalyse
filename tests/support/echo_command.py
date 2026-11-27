"""A command for registry and CLI tests: remembers the arguments it was called with."""
from finanzanalyse.cli.command import Command


class EchoCommand(Command):
    requires_init = False
    seen: dict = {}

    def configure(self, parser) -> None:
        parser.add_argument("--data")
        parser.add_argument("--verb")
        parser.add_argument("words", nargs="*")

    def run(self, args, ctx) -> int:
        type(self).seen = vars(args)
        return 0
