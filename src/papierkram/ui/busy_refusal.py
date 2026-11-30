"""The quick answer to a connection beyond LocalServer.MAX_ACTIVE: a short plain-text 503 with the security
headers, written from the accepting thread without reading the request (a few hundred bytes go into the
socket buffer at once; SEND_SECONDS bounds it anyway), then the connection is closed. Before closing, what
the client sends is read away for at most DRAIN_SECONDS: closing a socket with unread data resets the
connection, and Windows then drops the 503 the client has not read yet (seen when the request arrives just
after the refusal). That short wait on the accepting thread is the price of a readable refusal."""
from __future__ import annotations

import socket
import time

from .response import Response
from .security_headers import SecurityHeaders


class BusyRefusal:
    TEXT = "Gunnar, gerade laufen zu viele Anfragen gleichzeitig - bitte gleich noch einmal versuchen."
    SEND_SECONDS = 0.5
    DRAIN_BYTES = 65536
    DRAIN_SECONDS = 0.2

    @classmethod
    def payload(cls) -> bytes:
        response = Response.text(503, cls.TEXT)
        lines = ["HTTP/1.0 503 Service Unavailable", f"Content-Type: {response.content_type}",
                 f"Content-Length: {len(response.body)}", "Connection: close",
                 *(f"{name}: {value}" for name, value in SecurityHeaders.for_response(response))]
        return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + response.body

    @classmethod
    def send(cls, connection: socket.socket) -> None:
        try:
            connection.settimeout(cls.SEND_SECONDS)
            connection.sendall(cls.payload())
            connection.shutdown(socket.SHUT_WR)
            end, drained = time.monotonic() + cls.DRAIN_SECONDS, 0
            while drained < cls.DRAIN_BYTES and (left := end - time.monotonic()) > 0:
                connection.settimeout(left)
                chunk = connection.recv(cls.DRAIN_BYTES)
                if not chunk:       # the client has read the answer and closed
                    break
                drained += len(chunk)
        except OSError:     # TimeoutError: done waiting; others: the client is gone
            pass
