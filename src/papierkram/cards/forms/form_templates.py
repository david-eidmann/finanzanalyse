"""The template folder regeln/formulare/ (in the rules folder - RulesRoot: <repo>/regeln or settings.toml
[analysis] regeln): every *.toml is one template, its file name the template's name. Chooses the template of a
form: the one named, else the only one whose field names all exist in the form."""
from __future__ import annotations

from pathlib import Path

from ...analysis.rules_root import RulesRoot
from ...core.ignored_file_name import IgnoredFileName
from .form_error import FormError
from .form_template import FormTemplate
from .form_template_reader import FormTemplateReader


class FormTemplates:
    DIR_NAME = "formulare"

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    @classmethod
    def from_context(cls, ctx) -> "FormTemplates":
        return cls(RulesRoot.from_context(ctx).path / cls.DIR_NAME)

    def all(self) -> list[FormTemplate]:
        if not self.folder.is_dir():
            return []
        return [FormTemplateReader(p).read() for p in sorted(self.folder.glob("*.toml"))
                if p.is_file() and not IgnoredFileName.is_ignored(p.name)]

    def get(self, name: str) -> FormTemplate:
        path = self.folder / f"{name}.toml"
        if not path.is_file():
            known = ", ".join(t.name for t in self.all()) or "keine"
            raise FormError(f"keine Vorlage {name!r} in {self.folder} (vorhanden: {known})")
        return FormTemplateReader(path).read()

    def matching(self, form_fields: set[str]) -> list[FormTemplate]:
        return [t for t in self.all() if t.field_names() and not t.missing_in(form_fields)]

    def choose(self, name: str | None, form_fields: set[str]) -> FormTemplate | None:
        """the named template (it must fit the form), else the only fitting one, else None; several fitting
        templates are an error"""
        if name:
            template = self.get(name)
            missing = template.missing_in(form_fields)
            if missing:
                raise FormError(f"die Vorlage {name!r} passt nicht zum Formular: es fehlen die Felder "
                                f"{', '.join(missing)} - 'papierkram karten formular felder PDF' zeigt die Felder")
            return template
        fitting = self.matching(form_fields)
        if len(fitting) > 1:
            raise FormError(f"mehrere Vorlagen passen zum Formular ({', '.join(t.name for t in fitting)}) - "
                            "bitte --vorlage NAME angeben")
        return fitting[0] if fitting else None
