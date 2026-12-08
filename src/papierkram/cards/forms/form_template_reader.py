"""Reads one template file regeln/formulare/<name>.toml strictly into a FormTemplate. Every fault - an unknown key,
a placeholder naming an undeclared role, a card field the role's kind does not have, a format the field does not
take - is a FormError naming the file and the entry, so a typo shows when the template is read, not when a form
comes out half filled.

    [vorlage]      titel = "…", pflicht = ["Vertrags_Nr"]      (fields the call must set: Vertrags_Nr=…)
    [rollen.NAME]  art = "person"|"konto", optional = true, vorgabe = "konto.inhaber",
                   nur_wenn_anders_als = "kontoinhaber", hilfe = "…"
    [felder]       "Feld" = "{rolle.feld}" | ["{…}", "{…}"] | { werte = [...], optional = true }
    [ankreuzen]    "Feld" = true | false | { wenn = "rolle.feld", ist = ["Herr"] }
    [unterschrift] person = "ROLLE", seite = 1, x = …, y = …, breite = …, hoehe = …"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

from ..card_formatter import CardFormatter
from ..card_schema import CardSchema
from .box_rule import BoxRule
from .form_error import FormError
from .form_template import FormTemplate
from .signature_placement import SignaturePlacement
from .template_role import TemplateRole
from .template_value import TemplateValue
from .value_expression import ValueExpression
from .value_reference import ValueReference


class FormTemplateReader:
    SECTIONS = ("vorlage", "rollen", "felder", "ankreuzen", "unterschrift")
    ROLE_KEYS = ("art", "optional", "vorgabe", "nur_wenn_anders_als", "hilfe")
    _ROLE_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")

    def __init__(self, path: Path):
        self.path = Path(path)

    def read(self) -> FormTemplate:
        try:
            raw = tomllib.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as e:
            raise FormError(f"{self.path}: lässt sich nicht lesen ({e})") from None
        except tomllib.TOMLDecodeError as e:
            raise FormError(f"{self.path}: kein gültiges TOML ({e})") from None
        self._keys(raw, self.SECTIONS, "")
        head = self._table(raw, "vorlage")
        self._keys(head, ("titel", "pflicht"), "[vorlage]")
        roles = self._roles(self._table(raw, "rollen"))
        values = {name: self._value(name, entry, roles) for name, entry in self._table(raw, "felder").items()}
        boxes = {name: self._box(name, entry, roles) for name, entry in self._table(raw, "ankreuzen").items()}
        signer, placement = self._signature(self._table(raw, "unterschrift"), roles)
        return FormTemplate(
            name=self.path.stem, path=self.path, title=self._text(head.get("titel", self.path.stem), "[vorlage] titel"),
            roles=roles, values=values, boxes=boxes,
            required=tuple(self._texts(head.get("pflicht", []), "[vorlage] pflicht")),
            signer=signer, placement=placement)

    # --- sections ------------------------------------------------------------------------
    def _roles(self, table: dict) -> dict[str, TemplateRole]:
        roles = {}
        for name, entry in table.items():
            where = f"[rollen.{name}]"
            if not isinstance(entry, dict):
                raise self._error(where, "Tabelle erwartet (art = \"person\" oder \"konto\")")
            self._keys(entry, self.ROLE_KEYS, where)
            if not self._ROLE_NAME.match(name) or name == ValueReference.TODAY:
                raise self._error(where, "Rollenname aus a-z, 0-9 und '_' (nicht 'heute')")
            kind = entry.get("art")
            if kind not in ("person", "konto"):
                raise self._error(where, f"art = {kind!r} - erwartet \"person\" oder \"konto\"")
            roles[name] = TemplateRole(name, kind, optional=self._bool(entry.get("optional", False), where),
                                       help=self._text(entry.get("hilfe", ""), where))
        for name, entry in table.items():
            where = f"[rollen.{name}]"
            default = None
            if "vorgabe" in entry:
                source, _, field = self._text(entry["vorgabe"], where).partition(".")
                schema = CardSchema.of(roles[source].kind) if source in roles else None
                spec = schema.field(field) if schema else None
                if spec is None or spec.kind != "kuerzel_list":
                    raise self._error(where, f"vorgabe = {entry['vorgabe']!r} - erwartet rolle.feld mit einer Liste "
                                             "von Kürzeln, z. B. \"konto.inhaber\"")
                default = (source, field)
            same = entry.get("nur_wenn_anders_als")
            if same is not None and (same not in roles or same == name):
                raise self._error(where, f"nur_wenn_anders_als = {same!r} ist keine andere Rolle der Vorlage")
            if same is not None and not roles[name].optional:
                raise self._error(where, "nur_wenn_anders_als braucht optional = true")
            roles[name] = TemplateRole(name, roles[name].kind, roles[name].optional, default, same, roles[name].help)
        return roles

    def _value(self, name: str, entry, roles: dict) -> TemplateValue:
        where = f"[felder] {name!r}"
        optional = False
        if isinstance(entry, dict):
            self._keys(entry, ("werte", "optional"), where)
            optional = self._bool(entry.get("optional", False), where)
            entry = entry.get("werte")
        texts = [entry] if isinstance(entry, str) else entry
        if not isinstance(texts, list) or not texts or not all(isinstance(t, str) for t in texts):
            raise self._error(where, "erwartet einen Text, eine Liste von Texten oder { werte = [...] }")
        candidates = []
        for text in texts:
            try:
                expression = ValueExpression(text)
            except FormError as e:
                raise self._error(where, str(e)) from None
            for ref in expression.references():
                self._check_reference(ref, roles, where)
            candidates.append(expression)
        return TemplateValue(tuple(candidates), optional)

    def _box(self, name: str, entry, roles: dict) -> BoxRule:
        where = f"[ankreuzen] {name!r}"
        if isinstance(entry, bool):
            return BoxRule(fixed=entry)
        if not isinstance(entry, dict):
            raise self._error(where, "erwartet true, false oder { wenn = \"rolle.feld\", ist = [...] }")
        self._keys(entry, ("wenn", "ist"), where)
        role, _, field = self._text(entry.get("wenn", ""), where).partition(".")
        self._check_reference(ValueReference(role, field or None, None), roles, where)
        equals = entry.get("ist")
        equals = [equals] if isinstance(equals, str) else equals
        if not isinstance(equals, list) or not equals or not all(isinstance(e, str) and e for e in equals):
            raise self._error(where, "ist = [\"…\"] erwartet (ein oder mehrere Werte)")
        return BoxRule(role=role, field=field, equals=tuple(equals))

    def _signature(self, table: dict, roles: dict) -> tuple[str | None, SignaturePlacement | None]:
        if not table:
            return None, None
        where = "[unterschrift]"
        self._keys(table, ("person", "seite", "x", "y", "breite", "hoehe"), where)
        signer = table.get("person")
        if signer not in roles or roles[signer].kind != "person":
            raise self._error(where, f"person = {signer!r} ist keine Personenrolle der Vorlage")
        missing = [k for k in ("seite", "x", "y", "breite") if k not in table]
        if missing:
            raise self._error(where, f"es fehlt {', '.join(missing)}")
        placement = SignaturePlacement.of(table["seite"], table["x"], table["y"], table["breite"], table.get("hoehe"),
                                          where=f"{self.path}, {where}")
        return signer, placement

    # --- checks --------------------------------------------------------------------------
    def _check_reference(self, ref: ValueReference, roles: dict, where: str) -> None:
        if ref.is_today:
            if ref.fmt is not None and ref.fmt not in CardFormatter.DATE_FORMATS:
                raise self._error(where, f"{ref}: Format für ein Datum: {', '.join(CardFormatter.DATE_FORMATS)}")
            return
        role = roles.get(ref.source)
        if role is None:
            raise self._error(where, f"{ref}: keine Rolle {ref.source!r} in [rollen] (bekannt: "
                                     f"{', '.join(roles) or 'keine'}, dazu heute)")
        schema = CardSchema.of(role.kind)
        if ref.field not in CardFormatter.known_names(schema):
            raise self._error(where, f"{ref}: eine Karte der Art {role.kind} hat kein Feld {ref.field!r}")
        if ref.fmt is not None and ref.fmt not in CardFormatter.format_names(schema, ref.field):
            allowed = CardFormatter.format_names(schema, ref.field)
            raise self._error(where, f"{ref}: Format {ref.fmt!r} passt nicht (erlaubt: "
                                     f"{', '.join(allowed) or 'keins'})")

    def _table(self, raw: dict, key: str) -> dict:
        value = raw.get(key, {})
        if not isinstance(value, dict):
            raise self._error(f"[{key}]", "Tabelle erwartet")
        return value

    def _keys(self, table: dict, allowed: tuple[str, ...], where: str) -> None:
        unknown = [k for k in table if k not in allowed]
        if unknown:
            raise self._error(where or "Datei", f"unbekannt: {', '.join(unknown)} (erlaubt: {', '.join(allowed)})")

    def _text(self, value, where: str) -> str:
        if not isinstance(value, str):
            raise self._error(where, f"{value!r}: Text erwartet")
        return value

    def _texts(self, value, where: str) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise self._error(where, "Liste von Feldnamen erwartet")
        return value

    def _bool(self, value, where: str) -> bool:
        if not isinstance(value, bool):
            raise self._error(where, f"{value!r}: true oder false erwartet")
        return value

    def _error(self, where: str, message: str) -> FormError:
        return FormError(f"{self.path}, {where}: {message}")
