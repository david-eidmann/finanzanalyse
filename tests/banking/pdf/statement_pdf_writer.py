"""Writes small text PDFs for the tests: every text item at a given position (points from the top
left, as pdfplumber reports them), Helvetica 10 pt condensed to the width of the bank font, WinAnsi encoding (umlauts). No library needed."""
from __future__ import annotations

from pathlib import Path


class StatementPdfWriter:
    WIDTH, HEIGHT, SIZE = 595.0, 842.0, 10
    SCALE = 85          # horizontal scaling in percent: Helvetica is wider than the bank's font

    def write(self, path: Path, pages: list[list[tuple[float, float, str]]]) -> Path:
        """pages: per page a list of (x, top, text)"""
        objects: list[bytes] = []
        font_id = 3
        page_ids = [5 + 2 * n for n in range(len(pages))]      # objects 4, 6, ... are the contents
        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(pages)} >>".encode())
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        for n, items in enumerate(pages):
            stream = self._content(items)
            objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
            objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.WIDTH} {self.HEIGHT}] "
                           f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {4 + 2 * n} 0 R >>".encode())
        out = bytearray(b"%PDF-1.4\n")
        offsets = []
        for i, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        path.write_bytes(bytes(out))
        return path

    def _content(self, items) -> bytes:
        parts = []
        for x, top, text in items:
            y = self.HEIGHT - top - self.SIZE
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("cp1252")
            parts.append(b"BT /F1 %d Tf %d Tz 1 0 0 1 %.2f %.2f Tm (" % (self.SIZE, self.SCALE, x, y) + escaped + b") Tj ET")
        return b"\n".join(parts)
