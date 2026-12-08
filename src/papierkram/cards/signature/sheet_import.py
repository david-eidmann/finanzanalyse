"""'karten unterschrift blatt' and 'karten unterschrift setzen': turn a scanned sheet (every signature on it) or a
single picture / PDF area (one signature) into stored variants of Gunnar's signature. The pen comes from
PenEstimate unless given; with dry_run nothing is stored."""
from __future__ import annotations

from pathlib import Path

from ..card import Card
from .imported_signature import ImportedSignature
from .ink_image import InkImage
from .page_picture import PagePicture
from .pen_estimate import PenEstimate
from .sheet_splitter import SheetSplitter
from .signature_error import SignatureError
from .signature_store import SignatureStore
from .signature_variant import SignatureVariant


class SheetImport:
    def __init__(self, store: SignatureStore):
        self.store = store

    def sheet(self, card: Card, path: Path, pages: list[int] | None = None, turn: int = 0, pen: str | None = None,
              dry_run: bool = False) -> list[ImportedSignature]:
        SignatureStore.require_own(card)
        path = Path(path)
        if path.suffix.lower() == ".pdf":
            numbers = pages or list(range(1, PagePicture.pdf_page_count(path) + 1))
        else:
            numbers = [None]
        out = []
        for number in numbers:
            picture = PagePicture.load(path, page=number, turn=turn)
            for finding in SheetSplitter(picture.dpi).split(picture.image):
                finding.page = number
                chosen = pen or (finding.pen.pen if finding.pen else "unbekannt")
                item = ImportedSignature(finding, chosen)
                if finding.kept and not dry_run:
                    item.variant = self.store.add(card, finding.image, chosen, f"Blatt {picture.origin}",
                                                  unsure=bool(finding.unsure))
                out.append(item)
        return out

    def single(self, card: Card, path: Path, page: int | None = None, area=None, turn: int = 0,
               pen: str | None = None) -> SignatureVariant:
        SignatureStore.require_own(card)
        picture = PagePicture.load(path, page=page, area=area, turn=turn)
        cutout = InkImage(picture.image).cutout()
        if cutout is None:
            raise SignatureError(f"{picture.origin}: keine Tinte gefunden - Bild oder Bereich prüfen")
        if pen is None:
            pen = PenEstimate.of(cutout, None if picture.dpi_assumed else picture.dpi).pen
        return self.store.add(card, cutout, pen, picture.origin)
