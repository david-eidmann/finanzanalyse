"""--tag options -> groups of tag keys for ArchiveRepository.with_tags: every given tag is one group
(AND between them), a group holds the tag and everything it umfasst (design section 3: a tag
filter always includes its narrower tags). widened() adds the 'verwandt' tags as well."""
from __future__ import annotations

from .tag_catalog import TagCatalog
from .tag_key import TagKey


class TagFilter:
    def __init__(self, catalog: TagCatalog, tags: list[str]):
        self.catalog = catalog
        self.tags = [t for t in tags if t.strip()]
        for tag in self.tags:
            TagKey.of(tag)   # raises for an unusable tag

    def __bool__(self) -> bool:
        return bool(self.tags)

    def groups(self) -> list[frozenset[str]]:
        return [self.catalog.expand(t) for t in self.tags]

    def widened(self) -> list[frozenset[str]]:
        result = []
        for tag in self.tags:
            keys = set(self.catalog.expand(tag))
            for key in list(keys):
                for related in self.catalog.related(key):
                    keys |= self.catalog.expand(related)
            result.append(frozenset(keys))
        return result

    def notes(self) -> list[str]:
        """'arbeit (mit gärtnerei, coramaps)' for every tag that umfasst others"""
        result = []
        for tag in self.tags:
            narrower = self.catalog.narrower(tag)
            name = self.catalog.display(tag)
            result.append(f"{name} (mit {', '.join(narrower)})" if narrower else name)
        return result

    def spellings(self) -> list[list[str]]:
        """per given tag its full-text spellings (typed and catalogue name, '-' as blank), e.g.
        [['Kfz', 'kfz'], ['steuern']]"""
        return [list(dict.fromkeys(w.replace("-", " ") for w in (tag.strip(), self.catalog.display(tag))))
                for tag in self.tags]
