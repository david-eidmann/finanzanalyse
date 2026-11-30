"""Keeps every test away from Gunnar's real Claude API key - installed for each test by
TempDirTestCase.setUp, the common base of all tests that reach the documents code.

- TranscriberFactory.key_source() still answers with the real location (<repo>/.env, so messages and
  the location test stay true), but the source it returns takes the key from an explicit dict holding
  an obviously invented key: neither the process environment's CLAUDE_API_KEY nor <repo>/.env is read.
  A preview (dokumente intake/mails --dry-run) therefore sees "a key exists" without any real one.
- Guard: any ApiKeySource that would still read the process environment or open the real <repo>/.env
  (a test or a code path building its own source) is stopped with KeyAccessError and fails the test
  in its cleanup, even if the code under test swallows the error.
Tests that need "no key" or test the parsing build their own ApiKeySource on a temp file with an
explicit environ (mock.patch.object(TranscriberFactory, "key_source", return_value=...))."""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.transcription.api_key_source import ApiKeySource
from finanzanalyse.documents.transcription.transcriber_factory import TranscriberFactory


class KeyAccessError(AssertionError):
    """a test reached the real API key (process environment or <repo>/.env)"""


class KeyIsolation:
    DUMMY_KEY = "sk-ant-test-ERFUNDEN-0000-kein-echter-schluessel"

    def __init__(self, case: unittest.TestCase):
        self.case = case
        self.real_env_file = (DataDir.repo_root() / TranscriberFactory.ENV_FILE).resolve()
        self.violations: list[str] = []
        self.files_read: list[Path] = []     # env files any ApiKeySource opened during the test

    @classmethod
    def install(cls, case: unittest.TestCase) -> KeyIsolation:
        isolation = cls(case)
        real_key_source = TranscriberFactory.key_source      # bound classmethod: the real location
        original_read = ApiKeySource.read
        original_from_file = ApiKeySource._from_env_file

        def dummy_key_source() -> ApiKeySource:
            return ApiKeySource(real_key_source().env_file, environ={ApiKeySource.VARIABLE: cls.DUMMY_KEY})

        def guarded_read(source: ApiKeySource) -> str:
            if source._environ is os.environ:
                isolation._refuse(f"{source!r} would read the process environment")
            return original_read(source)

        def guarded_from_file(source: ApiKeySource) -> str:
            if source.env_file.resolve() == isolation.real_env_file:
                isolation._refuse(f"{source!r} would open the real {isolation.real_env_file}")
            isolation.files_read.append(source.env_file)
            return original_from_file(source)

        for target, name, new in ((TranscriberFactory, "key_source", dummy_key_source),
                                  (ApiKeySource, "read", guarded_read),
                                  (ApiKeySource, "_from_env_file", guarded_from_file)):
            patcher = mock.patch.object(target, name, new)
            patcher.start()
            case.addCleanup(patcher.stop)
        case.addCleanup(isolation._verify)   # runs before the patchers stop (cleanups are LIFO)
        return isolation

    def _refuse(self, what: str) -> None:
        self.violations.append(what)
        raise KeyAccessError(f"test reached the real API key: {what}")

    def _verify(self) -> None:
        if self.violations:
            self.case.fail("test reached the real API key: " + "; ".join(self.violations))
