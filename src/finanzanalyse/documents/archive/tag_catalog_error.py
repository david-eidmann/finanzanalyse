"""regeln/tags.toml is missing or invalid (unknown key, duplicate tag, unknown reference, cycle)."""
from .tag_error import TagError


class TagCatalogError(TagError):
    """the tag catalogue cannot be read"""
