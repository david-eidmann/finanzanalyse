"""Writes small test PDFs whose pages carry a raster image (a scan) and/or text lines: per page the
lines and the share of the page height the image covers (full width, from the top; 0 = no image).
A gray 2x2 pixel image is scaled up - pdfplumber reports it with the drawn size. No library needed."""
from __future__ import annotations

from pathlib import Path


class ScanPdfWriter:
    WIDTH, HEIGHT = 595.0, 842.0

    def write(self, path: Path, pages: list[tuple[tuple[str, ...], float]]) -> Path:
        objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
                                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                                b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray "
                                b"/BitsPerComponent 8 /Length 4 >>\nstream\n\x80\x90\xa0\xb0\nendstream"]
        page_ids = []
        for lines, coverage in pages:
            stream = self._content(lines, coverage)
            objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
            objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.WIDTH} {self.HEIGHT}] "
                           f"/Resources << /Font << /F1 3 0 R >> /XObject << /Im1 4 0 R >> >> "
                           f"/Contents {len(objects)} 0 R >>".encode())
            page_ids.append(len(objects))
        objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(pages)} >>".encode()
        out = bytearray(b"%PDF-1.4\n")
        offsets = []
        for i, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(out))
        return path

    def _content(self, lines: tuple[str, ...], coverage: float) -> bytes:
        parts = []
        if coverage:
            height = self.HEIGHT * coverage
            parts.append(f"q {self.WIDTH} 0 0 {height:.1f} 0 {self.HEIGHT - height:.1f} cm /Im1 Do Q")
        for i, line in enumerate(lines):
            text = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            parts.append(f"BT /F1 9 Tf 40 {self.HEIGHT - 60 - 14 * i:.1f} Td ({text}) Tj ET")
        return "\n".join(parts).encode("cp1252")
