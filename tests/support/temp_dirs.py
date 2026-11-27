"""Base TestCase with a fresh temporary directory per test and the logging handlers released."""
import tempfile
import unittest
from pathlib import Path

from finanzanalyse.core.log_setup import LogSetup


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="finanz_test_")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        LogSetup.reset()
        self._tmp.cleanup()
