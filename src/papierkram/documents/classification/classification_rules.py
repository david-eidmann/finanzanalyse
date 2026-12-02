"""regeln/einstufung.toml (committed, Gunnar's to edit; in the rules folder like tags.toml - RulesRoot):
the importance rubric that goes into every prompt, the fixed two-level category catalogue, and the estimate
table for documents that never get a call. Read strictly: an unknown key, a missing section, a duplicate
key, a main category without the sub-category 'sonstiges', a rule naming an unknown category or an
importance outside 1..10 is a ClassificationError naming the file and the place.

guide(): the text block that the transcription prompt, the header prompt and the classification call add to
their system text (rubric and catalogue), pairs(): every 'haupt/unter' (the enum of the answer schema), so
that a model answer can only be a pair of the catalogue. estimate(): the deterministic table - per field
the first rule that sets it, else [schaetzung_standard]."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

from ...analysis.rules_root import RulesRoot
from .category_entry import CategoryEntry
from .classification import Classification
from .classification_error import ClassificationError
from .estimate_rule import EstimateRule


class ClassificationRules:
    FILE_NAME = "einstufung.toml"
    KEY = re.compile(r"^[a-z0-9_]{1,40}$")
    OTHER = "sonstiges"
    UNCLEAR = ("sonstiges", "unklar")          # what the model answers when it cannot tell
    IMPORTANCE = (1, 10)
    _TOP = ("wichtigkeit", "kategorie", "schaetzung", "schaetzung_standard")

    def __init__(self, rubric: str, categories: tuple[CategoryEntry, ...], rules: tuple[EstimateRule, ...],
                 default: Classification, path: Path | None = None):
        self.rubric = rubric
        self.categories = categories
        self.rules = rules
        self.default = default
        self.path = path
        self._by_key = {c.key: c for c in categories}

    # --- loading -------------------------------------------------------------------------------------
    @classmethod
    def load(cls, ctx) -> "ClassificationRules":
        return cls.from_file(RulesRoot.from_context(ctx).path / cls.FILE_NAME)

    @classmethod
    def from_file(cls, path: Path | str) -> "ClassificationRules":
        path = Path(path)
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ClassificationError(f"Einstufungsregeln {path} fehlen") from None
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise ClassificationError(f"{path.name}: kein gültiges TOML ({e})") from None
        return cls.from_data(data, path)

    @classmethod
    def from_data(cls, data: dict, path: Path | None = None) -> "ClassificationRules":
        where = path.name if path else cls.FILE_NAME
        err = lambda place, text: ClassificationError(f"{where}: {place}: {text}")
        unknown = sorted(set(data) - set(cls._TOP))
        if unknown:
            raise err(unknown[0], "unbekannter Schlüssel")
        for key in cls._TOP:
            if key not in data:
                raise err(key, "fehlt")
        rubric_table = data["wichtigkeit"]
        if not isinstance(rubric_table, dict) or set(rubric_table) != {"regel"} \
                or not isinstance(rubric_table["regel"], str) or not rubric_table["regel"].strip():
            raise err("[wichtigkeit]", "genau 'regel' (Text) erwartet")
        categories = cls._categories(data["kategorie"], err)
        by_key = {c.key: c for c in categories}
        rules = tuple(cls._rule(item, f"schaetzung[{i}]", by_key, err)
                      for i, item in enumerate(cls._tables(data["schaetzung"], "schaetzung", err), 1))
        default = cls._rule(data["schaetzung_standard"], "schaetzung_standard", by_key, err, standard=True)
        if default.wichtigkeit is None or not default.kategorie:
            raise err("schaetzung_standard", "wichtigkeit und kategorie erwartet")
        return cls(rubric_table["regel"].strip(), categories, rules,
                   Classification(default.wichtigkeit, default.kategorie, default.unterkategorie), path)

    @staticmethod
    def _tables(value, place: str, err) -> list[dict]:
        if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
            raise err(place, f"[[{place}]]-Einträge erwartet")
        return value

    @classmethod
    def _categories(cls, value, err) -> tuple[CategoryEntry, ...]:
        result = []
        for i, item in enumerate(cls._tables(value, "kategorie", err), 1):
            place = f"kategorie[{i}]"
            entry = cls._entry(item, place, err, ("name", "titel", "beschreibung", "unter"))
            subs_raw = item.get("unter")
            if not isinstance(subs_raw, list) or not subs_raw or not all(isinstance(x, dict) for x in subs_raw):
                raise err(place + ".unter", "Liste von Unterkategorien erwartet")
            subs = tuple(cls._entry(s, f"{place}.unter[{j}]", err, ("name", "titel", "beschreibung"))
                         for j, s in enumerate(subs_raw, 1))
            if len({s.key for s in subs}) != len(subs):
                raise err(place, "eine Unterkategorie steht doppelt darin")
            if not any(s.key == cls.OTHER for s in subs):
                raise err(place, f"Unterkategorie {cls.OTHER!r} fehlt")
            result.append(CategoryEntry(entry.key, entry.title, entry.description, subs))
        if len({c.key for c in result}) != len(result):
            raise err("kategorie", "eine Kategorie steht doppelt darin")
        main, sub = cls.UNCLEAR
        if main not in {c.key for c in result} or next(c for c in result if c.key == main).sub(sub) is None:
            raise err("kategorie", f"'{main}/{sub}' fehlt (für Unerkennbares)")
        return tuple(result)

    @classmethod
    def _entry(cls, item: dict, place: str, err, allowed: tuple[str, ...]) -> CategoryEntry:
        unknown = sorted(set(item) - set(allowed))
        if unknown:
            raise err(f"{place}.{unknown[0]}", "unbekannter Schlüssel")
        key = item.get("name")
        if not isinstance(key, str) or not cls.KEY.match(key):
            raise err(f"{place}.name", "Schlüssel aus a-z, 0-9, _ erwartet")
        title, description = item.get("titel", key), item.get("beschreibung", "")
        if not isinstance(title, str) or not isinstance(description, str):
            raise err(place, "titel und beschreibung als Text erwartet")
        return CategoryEntry(key, title.strip() or key, description.strip())

    @classmethod
    def _rule(cls, item, place: str, by_key: dict, err, standard: bool = False) -> EstimateRule:
        if not isinstance(item, dict):
            raise err(place, "Tabelle erwartet")
        allowed = ("wichtigkeit", "kategorie") if standard else ("tags", "absender", "titel", "wichtigkeit",
                                                                   "kategorie")
        unknown = sorted(set(item) - set(allowed))
        if unknown:
            raise err(f"{place}.{unknown[0]}", "unbekannter Schlüssel")
        lists = {}
        for key in ("tags", "absender", "titel"):
            value = item.get(key, [])
            if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
                raise err(f"{place}.{key}", "Liste von Texten erwartet")
            lists[key] = value
        importance = item.get("wichtigkeit")
        low, high = cls.IMPORTANCE
        if importance is not None and (type(importance) is not int or not low <= importance <= high):
            raise err(f"{place}.wichtigkeit", f"ganze Zahl von {low} bis {high} erwartet")
        main, sub = "", ""
        if "kategorie" in item:
            pair = item["kategorie"]
            main, _, sub = pair.partition("/") if isinstance(pair, str) else ("", "", "")
            if main not in by_key or by_key[main].sub(sub) is None:
                raise err(f"{place}.kategorie", f"{pair!r}: 'haupt/unter' aus [[kategorie]] erwartet")
        if not standard and not any(lists.values()):
            raise err(place, "mindestens eine Angabe (tags, absender, titel)")
        if not standard and importance is None and not main:
            raise err(place, "setzt nichts (wichtigkeit oder kategorie)")
        return EstimateRule(tags=tuple(EstimateRule.tag_key(t) for t in lists["tags"]),
                            senders=tuple(EstimateRule.fold(t) for t in lists["absender"]),
                            titles=tuple(EstimateRule.fold(t) for t in lists["titel"]),
                            wichtigkeit=importance, kategorie=main, unterkategorie=sub)

    # --- catalogue -----------------------------------------------------------------------------------
    def pairs(self) -> tuple[str, ...]:
        """every 'haupt/unter' of the catalogue, in its order"""
        return tuple(f"{c.key}/{s.key}" for c in self.categories for s in c.subs)

    def known(self, main: str, sub: str = "") -> bool:
        entry = self._by_key.get(main)
        return entry is not None and (not sub or entry.sub(sub) is not None)

    def title(self, main: str, sub: str = "") -> str:
        """'Steuer', 'Steuer / Lohnsteuer'; an unknown key is shown as it is with a question mark"""
        entry = self._by_key.get(main)
        if entry is None:
            return f"{main}?" if main else ""
        if not sub:
            return entry.title
        child = entry.sub(sub)
        return f"{entry.title} / {child.title if child is not None else sub + '?'}"

    def guide(self) -> str:
        """the rubric and the catalogue for a system text (same for every document of a run: cacheable)"""
        lines = ["## Wichtigkeit und Kategorie", "",
                 "Stufe jedes Dokument ein: `wichtigkeit` (1 bis 10) nach dieser Regel von Gunnar:", "",
                 self.rubric, "",
                 "`kategorie`: genau eine Kombination `haupt/unter` aus dieser Liste – die, in deren Lebensbereich "
                 "Gunnar das Papier suchen würde. Passt keine, nimm die `sonstiges`-Unterkategorie der Hauptkategorie; "
                 "ist nicht zu erkennen, worum es geht, `sonstiges/unklar`. Nie eine Kategorie raten.", ""]
        for c in self.categories:
            lines.append(f"- `{c.key}` {c.title}: {c.description}" if c.description else f"- `{c.key}` {c.title}")
            for s in c.subs:
                lines.append(f"  - `{c.key}/{s.key}` {s.title}" + (f": {s.description}" if s.description else ""))
        return "\n".join(lines)

    # --- estimate without a call ---------------------------------------------------------------------
    def estimate(self, tags, sender: str, title: str) -> Classification:
        """the table: per field the first matching rule that sets it, else [schaetzung_standard]"""
        keys = frozenset(EstimateRule.tag_key(t) for t in tags)
        importance, main, sub = None, "", ""
        for rule in self.rules:
            if (importance is not None and main) or not rule.matches(keys, sender, title):
                continue
            if importance is None and rule.wichtigkeit is not None:
                importance = rule.wichtigkeit
            if not main and rule.kategorie:
                main, sub = rule.kategorie, rule.unterkategorie
        if importance is None:
            importance = self.default.wichtigkeit
        if not main:
            main, sub = self.default.kategorie, self.default.unterkategorie
        return Classification(importance, main, sub)
