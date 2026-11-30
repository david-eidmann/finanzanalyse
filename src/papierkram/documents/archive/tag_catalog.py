"""The tag catalogue regeln/tags.toml (committed; design section 3). Read strictly: an unknown key, a
duplicate tag (same TagKey), a reference to a tag that is not in the file or a cycle in 'umfasst'
is a TagCatalogError. The folder is the one the analysis module reads its rules from (RulesRoot:
<repo>/regeln, or settings.toml [analysis] regeln).

- display(name): the catalogue name for a known key, else the spelling used most in the store
  (tie: sorted first), else the trimmed lower-case input.
- expand(tag): the tag and everything it umfasst, transitively - a tag filter always uses this.
- related(tag): 'verwandt' in both directions (a search widens to these)."""
from __future__ import annotations

import tomllib
from collections import Counter
from pathlib import Path
from typing import Mapping

from ...analysis.rules_root import RulesRoot
from .catalog_tag import CatalogTag
from .tag_catalog_error import TagCatalogError
from .tag_error import TagError
from .tag_key import TagKey


class TagCatalog:
    FILE_NAME = "tags.toml"
    ENTRY_KEYS = ("name", "beschreibung")
    OPTIONAL_KEYS = ("umfasst", "verwandt")

    def __init__(self, tags: list[CatalogTag], path: Path | None = None):
        self.path = path
        self._tags = {t.key: t for t in tags}
        self._order = [t.key for t in tags]
        self._related: dict[str, set[str]] = {k: set() for k in self._order}
        for t in tags:
            for other in t.verwandt:
                self._related[t.key].add(other)
                self._related[other].add(t.key)
        self._expanded = {k: self._closure(k, ()) for k in self._order}

    # --- loading -------------------------------------------------------------------------------------
    @classmethod
    def load(cls, ctx) -> "TagCatalog":
        return cls.from_file(RulesRoot.from_context(ctx).path / cls.FILE_NAME)

    @classmethod
    def from_file(cls, path: Path | str) -> "TagCatalog":
        path = Path(path)
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise TagCatalogError(f"Schlagwortkatalog {path} fehlt") from None
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise TagCatalogError(f"{path.name}: kein gültiges TOML ({e})") from None
        return cls.from_data(data, path)

    @classmethod
    def from_data(cls, data: dict, path: Path | None = None) -> "TagCatalog":
        where = path.name if path else cls.FILE_NAME
        unknown = sorted(set(data) - {"tag"})
        if unknown:
            raise TagCatalogError(f"{where}: unbekannter Schlüssel {unknown[0]!r} (nur [[tag]]-Einträge)")
        raw = data.get("tag", [])
        if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
            raise TagCatalogError(f"{where}: [[tag]]-Einträge erwartet")
        entries, seen = [], {}
        for i, item in enumerate(raw, 1):
            entry = cls._entry(item, f"{where} [[tag]] Nr. {i}")
            if entry.key in seen:
                raise TagCatalogError(f"{where}: {entry.name!r} doppelt (wie {seen[entry.key]!r})")
            seen[entry.key] = entry.name
            entries.append(entry)
        for entry in entries:
            for ref in entry.umfasst + entry.verwandt:
                if ref not in seen:
                    raise TagCatalogError(f"{where}: {entry.name!r} verweist auf {ref!r}, das nicht im Katalog steht")
                if ref == entry.key:
                    raise TagCatalogError(f"{where}: {entry.name!r} verweist auf sich selbst")
        return cls(entries, path)

    @classmethod
    def _entry(cls, item: dict, where: str) -> CatalogTag:
        unknown = sorted(set(item) - set(cls.ENTRY_KEYS) - set(cls.OPTIONAL_KEYS))
        if unknown:
            raise TagCatalogError(f"{where}: unbekannter Schlüssel {unknown[0]!r}")
        for key in cls.ENTRY_KEYS:
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise TagCatalogError(f"{where}: {key!r} fehlt oder ist kein Text")
        lists = {}
        for key in cls.OPTIONAL_KEYS:
            value = item.get(key, [])
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                raise TagCatalogError(f"{where}: {key!r} muss eine Liste von Texten sein")
            try:
                lists[key] = tuple(dict.fromkeys(TagKey.of(x) for x in value))
            except TagError as e:
                raise TagCatalogError(f"{where}: {key}: {e}") from None
        name = item["name"].strip()
        try:
            key = TagKey.of(name)
        except TagError as e:
            raise TagCatalogError(f"{where}: {e}") from None
        return CatalogTag(name, key, item["beschreibung"].strip(), lists["umfasst"], lists["verwandt"])

    def _closure(self, key: str, path: tuple[str, ...]) -> frozenset[str]:
        if key in path:
            chain = " -> ".join(self._tags[k].name for k in path + (key,))
            raise TagCatalogError(f"{self.FILE_NAME}: Kreis in 'umfasst': {chain}")
        result = {key}
        for narrower in self._tags[key].umfasst:
            result |= self._closure(narrower, path + (key,))
        return frozenset(result)

    # --- questions -----------------------------------------------------------------------------------
    def __len__(self) -> int:
        return len(self._order)

    def entries(self) -> list[CatalogTag]:
        return [self._tags[k] for k in self._order]

    def get(self, tag: str) -> CatalogTag | None:
        return self._tags.get(TagKey.of(tag))

    def known(self, tag: str) -> bool:
        return TagKey.of(tag) in self._tags

    def display(self, tag: str, spellings: Mapping[str, Counter] | None = None) -> str:
        key = TagKey.of(tag)
        if key in self._tags:
            return self._tags[key].name
        used = (spellings or {}).get(key)
        if used:
            best = max(used.values())
            return sorted(s for s, n in used.items() if n == best)[0]
        return tag.strip().lower()

    def descriptions(self) -> tuple[tuple[str, str], ...]:
        """(name, description) of every known tag, in file order (for the transcription prompt)"""
        return tuple((self._tags[k].name, self._tags[k].beschreibung) for k in self._order)

    def expand(self, tag: str) -> frozenset[str]:
        """keys of the tag and of everything it umfasst (transitive)"""
        key = TagKey.of(tag)
        return self._expanded.get(key, frozenset({key}))

    def narrower(self, tag: str) -> list[str]:
        """display names of what the tag umfasst (transitive, without itself), in file order"""
        keys = self.expand(tag) - {TagKey.of(tag)}
        return [self._tags[k].name for k in self._order if k in keys]

    def related(self, tag: str) -> frozenset[str]:
        """keys of the tags 'verwandt' with this one (either direction)"""
        return frozenset(self._related.get(TagKey.of(tag), ()))
