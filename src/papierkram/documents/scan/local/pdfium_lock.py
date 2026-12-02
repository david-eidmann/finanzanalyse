"""One process-wide lock around every PDFium call (PDFium is not thread-safe, not even across documents)."""
import threading


class PdfiumLock:
    """Use `with PdfiumLock.LOCK:` around every pypdfium2 call in this package.

    The classes of this package take it themselves, so callers may use them from worker threads: the PDFium part
    is serialised (rendering is ~0.05 s per page), JPEG encoding and rotation run outside the lock. Code outside
    this package that calls pypdfium2 itself in threads must take the same lock.
    """

    LOCK = threading.RLock()
