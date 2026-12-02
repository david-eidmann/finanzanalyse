"""The key of one source place on the list 'nicht aufgenommen' (document_not_filed.source_key), from its
Provenance - the same function for a file that was staged or planned and for a mail attachment that
was never extracted (Provenance.mail built from the index hit and the attachment):

- mail:    'mail:<message_id>:<attachment>' ('mail:#<mail_id>:...' without a Message-ID; without both
           'mail:?<date>|<sender>|<subject>:...');
- datei:   'datei:<path>' (os.path.normcase of the absolute path);
- eingang: 'eingang:<path>' (os.path.normcase of the absolute path of the file in the drop zone, so
           inbox/dokumente/x.pdf and inbox/dokumente/lokal/x.pdf are two places; the provenance holds
           only the name) - without a path 'eingang:<name>';
- scan:    'scan:<feed name>:<pages>' (pages cut out of a raw scanner feed, Provenance.scan).

Two sources of the same place (two attachments of the same name in one mail, two members of one ZIP
archive whose paths are equal or differ only in case): the caller counts them in their order (the
mail's attachment list - the index's 'position' order -, the archive's member list); the first keeps
the plain key, the n-th gets '#<n>' appended (same_name_index) - for every kind, so the one that got
in never takes the row of the one that did not.

handle(key): the short handle of a place for commands ('eintrag' in JSON, 'dokumente ausschliessen'):
the SHA-256 of the key's text - every row has one, also a mail attachment that was never read."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from ..archive.provenance import Provenance


class NotFiledKey:
    @staticmethod
    def handle(source_key: str) -> str:
        """64 hex characters, the same for the same place in every run"""
        return hashlib.sha256(source_key.encode("utf-8")).hexdigest()

    @staticmethod
    def of(provenance: Provenance, same_name_index: int = 1, path: Path | None = None) -> str:
        """path: where the source lies (used for 'eingang', whose provenance has only the name)"""
        p = provenance
        suffix = f"#{same_name_index}" if same_name_index > 1 else ""
        if p.art == Provenance.MAIL:
            if p.message_id:
                mail = p.message_id
            elif p.mail_id is not None:
                mail = f"#{p.mail_id}"
            else:
                mail = f"?{p.datum.isoformat() if p.datum else ''}|{p.absender}|{p.betreff}"
            return f"mail:{mail}:{p.anhang}{suffix}"
        if p.art == Provenance.FILE:
            return f"datei:{os.path.normcase(os.path.abspath(p.pfad))}{suffix}"
        if p.art == Provenance.SCAN:        # pages of a raw feed: the same place from run to run
            return f"scan:{p.pfad}:{p.seiten}{suffix}"
        return f"eingang:{os.path.normcase(os.path.abspath(path) if path is not None else p.pfad)}{suffix}"
