"""The key of one source place on the list 'nicht aufgenommen' (document_not_filed.source_key), from its
Provenance - the same function for a file that was staged or planned and for a mail attachment that
was never extracted (Provenance.mail built from the index hit and the attachment):

- mail:    'mail:<message_id>:<attachment>' ('mail:#<mail_id>:...' without a Message-ID; without both
           'mail:?<date>|<sender>|<subject>:...'). Two attachments of the same name in one mail: the
           caller counts them in the order of the mail's attachment list (the index's 'position'
           order); the first keeps the plain key, the n-th gets '#<n>' appended (same_name_index);
- datei:   'datei:<path>' (os.path.normcase of the absolute path);
- eingang: 'eingang:<path>' (os.path.normcase of the absolute path of the file in the drop zone, so
           inbox/dokumente/x.pdf and inbox/dokumente/lokal/x.pdf are two places; the provenance holds
           only the name) - without a path 'eingang:<name>'."""
from __future__ import annotations

import os
from pathlib import Path

from ..archive.provenance import Provenance


class NotFiledKey:
    @staticmethod
    def of(provenance: Provenance, same_name_index: int = 1, path: Path | None = None) -> str:
        """path: where the source lies (used for 'eingang', whose provenance has only the name)"""
        p = provenance
        if p.art == Provenance.MAIL:
            if p.message_id:
                mail = p.message_id
            elif p.mail_id is not None:
                mail = f"#{p.mail_id}"
            else:
                mail = f"?{p.datum.isoformat() if p.datum else ''}|{p.absender}|{p.betreff}"
            suffix = f"#{same_name_index}" if same_name_index > 1 else ""
            return f"mail:{mail}:{p.anhang}{suffix}"
        if p.art == Provenance.FILE:
            return f"datei:{os.path.normcase(os.path.abspath(p.pfad))}"
        return f"eingang:{os.path.normcase(os.path.abspath(path) if path is not None else p.pfad)}"
