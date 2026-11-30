"""Base TestCase with a fresh temporary directory per test and the logging handlers released.
(Not named temp_*: .gitignore blocks that prefix for the atomic writes.)

The directory is removed by a cleanup, so it also goes when setUp of a subclass fails half-way;
cleanups a subclass adds later (closing a database) run before it.

Every test also runs with KeyIsolation installed: an invented API key, the real one (environment,
<repo>/.env) never read - a test that would read it fails."""
import tempfile
import unittest
from pathlib import Path

from finanzanalyse.core.log_setup import LogSetup
from support.key_isolation import KeyIsolation


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="finanz_test_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(LogSetup.reset)  # releases the log file before the folder goes
        self.key_isolation = KeyIsolation.install(self)

    def tearDown(self):
        LogSetup.reset()
