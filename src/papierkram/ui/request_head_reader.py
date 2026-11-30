"""The raw reading side of one connection with a deadline for the whole request head (request line and
headers): every recv waits at most until the deadline, then TimeoutError - which BaseHTTPRequestHandler
answers by closing the connection. A socket timeout alone counts per recv, so a client sending one byte
every few seconds would hold its server thread for ever. Wrapped in an io.BufferedReader as the handler's
rfile; the server never reads more than the head (GET only, no body)."""
from __future__ import annotations

import io
import socket
import time
from typing import Callable


class RequestHeadReader(io.RawIOBase):
    def __init__(self, connection: socket.socket, seconds: float, clock: Callable[[], float] = time.monotonic):
        super().__init__()
        self.connection = connection
        self.seconds = seconds
        self.clock = clock
        self.end = clock() + seconds

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        left = self.end - self.clock()
        if left <= 0:
            raise TimeoutError(f"request head not complete within {self.seconds:g} s")
        self.connection.settimeout(left)
        return self.connection.recv_into(buffer)
