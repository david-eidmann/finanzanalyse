"""Other processes for the run lock and staging tests: one that keeps running (a living foreign
run) and the id of one that has ended (a crashed run). Only the test's own child processes.

A living process waits for its stdin to close; it is ended by closing it, not killed - with the
venv's python launcher a killed launcher would leave the real interpreter running."""
from __future__ import annotations

import subprocess
import sys


class ForeignProcess:
    WAIT_FOR_STDIN = "import sys; sys.stdin.read()"

    def __init__(self, code: str = WAIT_FOR_STDIN, env: dict | None = None):
        self.process = subprocess.Popen([sys.executable, "-c", code], env=env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    @property
    def pid(self) -> int:
        """the started process (with the venv launcher: the launcher, alive as long as the interpreter)"""
        return self.process.pid

    def running(self) -> bool:
        return self.process.poll() is None

    def finish(self) -> None:
        """close its stdin and wait until it has ended (idempotent)"""
        if self.process.returncode is not None:
            return
        try:
            self.process.communicate("\n", timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.communicate()

    stop = finish

    @classmethod
    def ended_pid(cls) -> int:
        """the id of a process that has ended (not reused within a test run in practice)"""
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait(timeout=30)
        return process.pid
