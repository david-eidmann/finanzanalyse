"""Gunnar's private name list on the text a header call would send: papers of his family (and other third persons)
never go to the API (PrivateNames, settings.toml [privat]). A scan's file name says nothing, so the transcript is
checked - the one place that decides a hit (PrivateNames.find). Any hit, certain or ambiguous, refuses the call
(fail closed: no classification call is made for a scan); the header is then built locally like for a bank paper
(HeaderStage) and the document is filed with a note. The page images were read before - unavoidable for a scan
without text layer; this keeps the text from going out a second time."""
from __future__ import annotations

from ...private_names import PrivateNames


class HeaderPrivateCheck:
    MARK = "private Namensliste"

    def __init__(self, config):
        self.names = PrivateNames.from_config(config)

    def refusal(self, ref: str, text: str) -> str:
        """'' when the text names nobody of the list, else the German reason (starts with the doc ref)"""
        finding = self.names.find([text])
        if finding is None:
            return ""
        how = "sicher" if finding.certain else "möglicher Treffer"
        return (f"{ref}: nennt '{finding.pattern.written}' von der {self.MARK} ({how}) - Unterlagen der Familie "
                "gehen nie an die API; Kopf lokal erstellt")
