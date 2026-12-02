"""A chunk label (bereich) that cannot be set as given."""
from __future__ import annotations

from ..documents_error import DocumentsError


class ChunkError(DocumentsError):
    pass
