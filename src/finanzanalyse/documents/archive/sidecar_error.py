"""A sidecar (.md next to an archived original) cannot be read: unknown key, wrong type, bad date,
bad id. A sidecar that cannot be read is never rewritten by the program."""
from ..documents_error import DocumentsError


class SidecarError(DocumentsError):
    """the header of a sidecar violates the format (message names file and key)"""
