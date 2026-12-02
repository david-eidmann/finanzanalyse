"""Provider of 'Nicht aufgenommen': the source places (mail attachments, folder files, inbox files) a run of
'dokumente intake' or 'dokumente mails' looked at and did not archive - read through NotFiledListing on the
read-only connection of the request (no SQL here, the request's deadline applies). What got into the
archive since by any way is not on the list (NotFiledListing hides it).

The list is sent complete and the page filters and pages it (a few thousand rows at most; the listing has no
paging). A database not migrated to the list yet answers 'verfuegbar': False with what to do."""
from __future__ import annotations

from ..documents.notfiled.not_filed_listing import NotFiledListing
from ..documents.notfiled.not_filed_reason import NotFiledReason
from ..documents.notfiled.not_filed_table_error import NotFiledTableError
from .not_filed_json import NotFiledJson


class NotFiledSources:
    MISSING = ("Gunnar, die Liste der nicht aufgenommenen Quellen gibt es in dieser Datenbank noch nicht (sie ist "
               "noch nicht auf dem neuen Stand). Einmal 'papierkram dokumente nicht-aufgenommen' aufrufen - das bringt "
               "sie auf den Stand -, dann die Seite neu laden.")

    def to_dict(self, connection) -> dict:
        """the 'quellen' part of /api/nicht_aufgenommen"""
        listing = NotFiledListing(connection)
        try:
            counts = listing.counts()
            entries = listing.entries()
        except NotFiledTableError:
            return {"verfuegbar": False, "hinweis": self.MISSING, "anzahl": {k: {} for k in NotFiledReason.KINDS},
                    "gruende": NotFiledJson.reasons({}), "eintraege": []}
        return {"verfuegbar": True, "hinweis": None, "anzahl": counts, "gruende": NotFiledJson.reasons(counts),
                "eintraege": NotFiledJson.many(entries)}

    def summary(self, connection) -> dict:
        """only the numbers (the overview): 'verfuegbar', 'hinweis' and 'gruende' as in to_dict, no entries"""
        try:
            counts = NotFiledListing(connection).counts()
        except NotFiledTableError:
            return {"verfuegbar": False, "hinweis": self.MISSING, "gruende": NotFiledJson.reasons({})}
        return {"verfuegbar": True, "hinweis": None, "gruende": NotFiledJson.reasons(counts)}

    def failed(self, connection) -> int | None:
        """how many sources failed (the nav badge); None when the list does not exist yet"""
        try:
            counts = NotFiledListing(connection).counts(kind=NotFiledReason.FAILED)
        except NotFiledTableError:
            return None
        return sum(counts.get(NotFiledReason.FAILED, {}).values())
