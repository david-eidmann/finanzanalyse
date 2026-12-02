"""regeln/einstufung.toml cannot be read, a value is not in the catalogue, or a classification run cannot start."""
from ..documents_error import DocumentsError


class ClassificationError(DocumentsError):
    """the classification rules or a classification request are not as expected"""
