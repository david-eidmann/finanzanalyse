"""Writes the filled copy of a form (pypdf): the original cloned unchanged, the planned values set
(update_page_form_field_values creates appearance streams for the text fields and sets NeedAppearances, so a
viewer that rebuilds appearances and one that does not both show the values; a check box gets /V and /AS), the
signature stamped when asked, written atomically to the target. The original is never touched."""
from __future__ import annotations

import logging
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from .field_change import FieldChange
from .pdf_form import PdfForm
from .signature_stamp import SignatureStamp

log = logging.getLogger("papierkram.cards.forms")


class FormWriter:
    def write(self, form: PdfForm, changes: list[FieldChange], target: Path,
              stamp: SignatureStamp | None = None) -> tuple[float, float] | None:
        from pypdf import PdfWriter

        writer = PdfWriter(clone_from=form.reader)
        values = {c.field.name: c.new for c in changes if c.writes}
        if values:
            writer.update_page_form_field_values(None, values, auto_regenerate=True)
        size = stamp.apply(writer) if stamp is not None else None
        with AtomicWriter(target).temp_file() as tmp:
            with open(tmp, "wb") as f:
                writer.write(f)
        log.info("form %s filled into %s: %d fields, signed=%s", form.path, target, len(values), stamp is not None)
        return size
