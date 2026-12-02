"""The PDF of one planned document, cut out of the raw feeds in scan/roh/: the pages in reading order, imported
with pypdfium2 (the original JPEG streams, no re-encoding), each page's /Rotate set to its final rotation so
the PDF shows upright, written atomically (AtomicWriter).

Deterministic bytes: PDFium writes a random file /ID and the save time as /CreationDate. Both are replaced
by values of the same length (the /ID from the ordered page hashes and rotations, the date from the scan time
of the first feed), so the cross-reference offsets stay valid and two assemblies of the same document give
the same bytes - the archive recognises a re-filed document as 'schon im Archiv'.

Every PDFium call runs under PdfiumLock (one process-wide lock). The result is checked: it opens, has
exactly the planned page count and every page carries its rotation; otherwise ScanError."""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import re
from pathlib import Path

import pypdfium2 as pdfium

from ....core.atomic_writer import AtomicWriter
from ..local.pdfium_lock import PdfiumLock
from ..scan_error import ScanError
from ..scan_store import ScanStore
from .assembly_page import AssemblyPage


class DocumentAssembler:
    ID = re.compile(rb"/ID\[<([0-9A-Fa-f]{32})><([0-9A-Fa-f]{32})>\]")
    DATE = re.compile(rb"/CreationDate\(D:(\d{14})")

    def __init__(self, store: ScanStore):
        self.store = store

    def assemble(self, pages: list[AssemblyPage], target: Path) -> Path:
        if not pages:
            raise ScanError(f"{target.name}: ein Dokument ohne Seiten wird nicht abgelegt")
        data = self.pdf_bytes(pages)
        self.check(data, pages, target.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        return AtomicWriter(target).write_bytes(data)

    def pdf_bytes(self, pages: list[AssemblyPage]) -> bytes:
        sources: dict[str, pdfium.PdfDocument] = {}
        buffer = io.BytesIO()
        with PdfiumLock.LOCK:
            target = pdfium.PdfDocument.new()
            try:
                for i, page in enumerate(pages):
                    source = sources.get(page.feed.sha256)
                    if source is None:
                        path = self.store.raw_path(page.feed)
                        try:
                            source = sources[page.feed.sha256] = pdfium.PdfDocument(path)
                        except (pdfium.PdfiumError, OSError) as e:
                            raise ScanError(f"Rohstapel {page.feed.file} lässt sich nicht öffnen: {e}") from e
                    if not 1 <= page.number <= len(source):
                        raise ScanError(f"Rohstapel {page.feed.file} hat keine Seite {page.number}")
                    target.import_pages(source, [page.number - 1], index=i)
                    target[i].set_rotation(page.rotation)
                target.save(buffer)
            finally:
                target.close()
                for source in sources.values():
                    source.close()
        return self._stable(buffer.getvalue(), pages)

    def _stable(self, data: bytes, pages: list[AssemblyPage]) -> bytes:
        seed = "\n".join(f"{p.feed.sha256}:{p.number}:{p.hash}:{p.rotation}" for p in pages)
        file_id = hashlib.sha256(seed.encode()).hexdigest()[:32].upper().encode()
        data, n = self.ID.subn(b"/ID[<" + file_id + b"><" + file_id + b">]", data, count=1)
        if n != 1:
            raise ScanError("PDF ohne /ID-Eintrag - unerwartete Ausgabe von PDFium")
        stamp = self._stamp(pages[0].feed.scanned).encode()
        return self.DATE.sub(b"/CreationDate(D:" + stamp, data, count=1)

    @staticmethod
    def _stamp(iso: str) -> str:
        try:
            when = dt.datetime.fromisoformat(iso)
        except (TypeError, ValueError):
            when = dt.datetime(2000, 1, 1)
        return when.strftime("%Y%m%d%H%M%S")

    @staticmethod
    def check(data: bytes, pages: list[AssemblyPage], name: str) -> None:
        with PdfiumLock.LOCK:
            try:
                pdf = pdfium.PdfDocument(data)
            except pdfium.PdfiumError as e:
                raise ScanError(f"{name}: das zusammengesetzte PDF lässt sich nicht öffnen: {e}") from e
            try:
                if len(pdf) != len(pages):
                    raise ScanError(f"{name}: {len(pdf)} Seiten statt {len(pages)}")
                for i, page in enumerate(pages):
                    if pdf[i].get_rotation() != page.rotation:
                        raise ScanError(f"{name}: Seite {i + 1} hat Drehung {pdf[i].get_rotation()} statt "
                                        f"{page.rotation}")
            finally:
                pdf.close()
