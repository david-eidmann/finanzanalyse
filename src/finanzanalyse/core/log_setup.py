"""Logging: everything below the 'finanzanalyse' logger goes to a rotating file in the data
dir; errors (or info with --verbose) also to stderr - expected failures reach Gunnar via
Output, so they are logged as warnings. Calling configure again replaces the
handlers it added before (tests and repeated CLI calls in one process)."""
from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path


class LogSetup:
    LOGGER_NAME = "finanzanalyse"
    FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
    _MARK = "_finanzanalyse_handler"

    @classmethod
    def configure(cls, log_file: Path | None, verbose: bool = False) -> logging.Logger:
        root = logging.getLogger(cls.LOGGER_NAME)
        cls.reset()
        root.setLevel(logging.DEBUG)
        fmt = logging.Formatter(cls.FORMAT)
        if log_file is not None:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            fh = logging.handlers.RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3,
                                                      encoding="utf-8")
            fh.setFormatter(fmt)
            fh.setLevel(logging.DEBUG)
            cls._add(root, fh)
        if sys.stderr is not None:  # pythonw has no console
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            sh.setLevel(logging.INFO if verbose else logging.ERROR)  # user text goes through Output
            cls._add(root, sh)
        return root

    @classmethod
    def reset(cls) -> None:
        """remove and close the handlers configure added (releases the log file on Windows)"""
        root = logging.getLogger(cls.LOGGER_NAME)
        for h in list(root.handlers):
            if getattr(h, cls._MARK, False):
                root.removeHandler(h)
                h.close()

    @classmethod
    def _add(cls, root: logging.Logger, handler: logging.Handler) -> None:
        setattr(handler, cls._MARK, True)
        root.addHandler(handler)
