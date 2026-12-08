"""papierkram karten formular felder PDF [--json]: the AcroForm fields of a PDF (name, kind, value, MaxLen, states,
page, rectangle) and which template fits. IBAN-like values are shown masked."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..forms.form_templates import FormTemplates
from ..forms.pdf_form import PdfForm
from ..forms.value_mask import ValueMask


class KartenFormularFelderCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("pdf", metavar="PDF", help="das Formular (wird nur gelesen)")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        form = PdfForm.open(args.pdf)
        fields = form.fields()
        fitting = [t.name for t in FormTemplates.from_context(ctx).matching({f.name for f in fields})]
        if args.json:
            ctx.output.line(json.dumps({"datei": str(form.path), "seiten": form.page_count, "vorlagen": fitting,
                                        "felder": [f.as_json(ValueMask.show(f.value)) for f in fields]},
                                       ensure_ascii=False, indent=2))
            return 0
        if not fields:
            ctx.output.info(f"Gunnar, {form.path.name} hat keine Formularfelder ({form.page_count} Seite(n)) - "
                            "füllen geht dann nicht, unterschreiben nur mit --unterschrift-bei.")
            return 0
        width = max(len(f.name) for f in fields)
        for f in fields:
            extra = []
            if f.max_len is not None:
                extra.append(f"max. {f.max_len}")
            if f.states:
                extra.append("Zustände " + " ".join(f.states))
            if f.rect:
                extra.append(f"S. {f.page} [{', '.join(f'{v:.0f}' for v in f.rect)}]")
            value = ValueMask.show(f.value)
            ctx.output.line(f"  {f.name:<{width}}  {f.kind:<13} {('= ' + value) if value else '':<24} "
                            f"{'; '.join(extra)}")
        which = f"passende Vorlage: {', '.join(fitting)}" if fitting else "keine Vorlage passt"
        ctx.output.info(f"Gunnar, {len(fields)} Feld(er) in {form.path.name}; {which}.")
        return 0
