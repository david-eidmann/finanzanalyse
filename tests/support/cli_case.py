"""Base TestCase for running 'finanz' in-process: a data dir and a cloud folder below the temp
dir, a fake keyring, captured stdout/stderr."""
import io
import sys
from unittest import mock

from finanzanalyse.cli.main import Cli
from finanzanalyse.cli.output import Output
from support.fake_keyring import FakeKeyring
from support.scratch_dirs import TempDirTestCase


class CliCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.keyring = FakeKeyring()
        self.data = self.tmp / "daten"
        self.cloud = self.tmp / "cloud" / "fin"

    def finanz(self, *argv, stdin=None, registry=None, migrations_dir=None):
        """(exit code, stdout, stderr) of 'finanz --data-dir <self.data> argv...'"""
        out, err = io.StringIO(), io.StringIO()
        cli = Cli(Output(out, err), key_backend=self.keyring, registry=registry,
                  migrations_dir=migrations_dir)
        with mock.patch.object(sys, "stdin", stdin or io.StringIO("")):
            code = cli.run(["--data-dir", str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()
