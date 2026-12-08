"""'karten formular fuellen': reads the form, chooses the template, binds the roles, plans every field
(FormFillPlanner), checks the target (PrivateOutputPath) and writes the copy (FormWriter) - or, with dry_run, only
plans. Signing only when asked (sign=True): the template's signing role (or, without one, the person with rolle
'ich') must be Gunnar's own card; the variant is chosen by SignatureChooser (random ballpoint by default)."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from ..card_formatter import CardFormatter
from ..card_store import CardStore
from ..private_output_path import PrivateOutputPath
from ..signature.signature_chooser import SignatureChooser
from ..signature.signature_store import SignatureStore
from .form_error import FormError
from .form_fill_planner import FormFillPlanner
from .form_fill_result import FormFillResult
from .form_templates import FormTemplates
from .form_value_resolver import FormValueResolver
from .form_writer import FormWriter
from .pdf_form import PdfForm
from .role_bindings import RoleBindings
from .sign_request import SignRequest
from .signature_stamp import SignatureStamp


class FormFill:
    _ROLE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")

    def __init__(self, store: CardStore, templates: FormTemplates, signatures: SignatureStore,
                 output: PrivateOutputPath):
        self.store = store
        self.templates = templates
        self.signatures = signatures
        self.output = output

    def run(self, source: Path, target: Path, args: list[str], template_name: str | None = None,
            day: datetime.date | None = None, sign: SignRequest | None = None, dry_run: bool = False,
            replace: bool = False) -> FormFillResult:
        form = PdfForm.open(source)
        target = self.output.check(target, source=form.path, replace=replace, suffix=".pdf")
        fields = form.fields()
        names = {f.name for f in fields}
        template = self.templates.choose(template_name, names)
        roles, assignments = self._split(args, template, names)
        bindings = RoleBindings(self.store, template, roles)
        formatter = CardFormatter(self.store.all())
        resolver = FormValueResolver(bindings, formatter, day or datetime.date.today())
        changes = FormFillPlanner(fields, template, bindings, resolver, formatter).plan(assignments)
        result = FormFillResult(form.path, target, template, bindings.describe(), changes, dry_run)
        stamp = self._stamp(sign, template, bindings, result) if sign is not None else None
        if not dry_run:
            result.size = FormWriter().write(form, changes, target, stamp)
        return result

    def _split(self, args: list[str], template, names: set[str]) -> tuple[dict, dict]:
        roles, assignments = {}, {}
        for arg in args:
            name, sep, value = arg.partition("=")
            if not sep or not name:
                raise FormError(f"{arg!r}: erwartet ROLLE=kuerzel oder FELD=wert")
            if template is not None and name in template.roles:
                target = roles
            elif name in names:
                target = assignments
            elif template is None and self._ROLE.match(name):
                target = roles
            else:
                known = ", ".join(template.roles) if template else "frei"
                raise FormError(f"{name!r} ist weder ein Feld des Formulars noch eine Rolle (Rollen: {known})")
            if name in target:
                raise FormError(f"{name!r} ist zweimal angegeben")
            target[name] = value
        return roles, assignments

    def _stamp(self, sign: SignRequest, template, bindings: RoleBindings, result: FormFillResult) -> SignatureStamp:
        if template is not None and template.signer:
            if template.signer not in bindings.cards:
                raise FormError(f"die Rolle {template.signer}, die unterschreibt, ist offen")
            signer = bindings.cards[template.signer]
        else:
            signer = self.store.get(SignatureStore.OWN_ROLE)
        SignatureStore.require_own(signer)
        placement = sign.placement or (template.placement if template else None)
        if placement is None:
            raise FormError("wohin die Unterschrift kommt, sagt weder die Vorlage noch der Aufruf - "
                            "--unterschrift-bei SEITE,x,y,breite[,hoehe] angeben")
        variant = SignatureChooser().choose(self.signatures.variants(signer), sign.pen, sign.number)
        result.signer, result.variant, result.placement = signer.key, variant, placement
        return SignatureStamp(self.signatures.image_path(signer, variant), placement)
