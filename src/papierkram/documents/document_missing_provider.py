"""Fehlliste, documents: which expected documents an Akte lacks in the archive (policy, proof of the
current premium, terms and conditions, documents akte.toml names as quelle). What a document is
comes from its tags; documents without an Akte are normal and not listed.

While files of an Akte still lie in its old dokumente/ folder and are not in the archive
(LegacyBacklog, between migration 0200 and the takeover), the archive cannot judge that Akte fully:
it gets one item naming 'papierkram dokumente uebernehmen' first, and each document item of it says that
the document may only wait in the old folder. The akten/ tree is found through the settings of the data dir the database belongs to
(a provider is built without arguments)."""
from __future__ import annotations

import dataclasses
import datetime as dt

from ..contracts.akte_record import AkteRecord
from ..contracts.missing_context import MissingContext
from ..contracts.missing_item import MissingItem
from ..contracts.missing_provider import MissingProvider
from ..core.config import Config
from ..core.data_dir import DataDir
from .akte_documents import AkteDocuments
from .akte_tree_scanner import AkteTreeScanner
from .akten_root import AktenRoot
from .archive.archive_repository import ArchiveRepository
from .legacy_backlog import LegacyBacklog


class DocumentMissingProvider(MissingProvider):
    name = "Dokumente"
    MAYBE_LEGACY = f"liegt vielleicht nur noch im Altbestand dokumente/ ('{LegacyBacklog.COMMAND}')"
    RECENT_DAYS = 400                        # a premium document younger than this counts for the current premium
    POLICY_TAGS = ("police", "vertrag")
    PREMIUM_TAGS = ("rechnung", "police")
    TERMS_TAGS = ("bedingungen",)

    def items(self, context: MissingContext) -> list[MissingItem]:
        documents = AkteDocuments.by_akte(context.database)
        backlog = self._backlog(context)
        result = []
        for record in context.akten:
            if not (record.has_toml and record.status in ("active", "cancelled")):
                continue
            items = self._for(record, AkteDocuments.of(documents, record.akte_key), context)
            pending = backlog.pending_of(record.akte_key)
            if pending:
                items = [self._not_taken_over(record, pending)] + [
                    dataclasses.replace(i, where=f"{self.MAYBE_LEGACY} - {i.where}") for i in items]
            result += items
        return result

    @staticmethod
    def _backlog(context: MissingContext) -> LegacyBacklog:
        data_dir = DataDir(context.database.path.parent)
        if not data_dir.settings_path.is_file():
            return LegacyBacklog()
        root = AktenRoot.from_config(Config.load(data_dir.settings_path))
        if not root.path.is_dir():
            return LegacyBacklog()
        return LegacyBacklog.of(AkteTreeScanner(root).scan().files, ArchiveRepository(context.database))

    @staticmethod
    def _not_taken_over(r: AkteRecord, pending: int) -> MissingItem:
        return MissingItem(90, r.akte_key, f"{pending} Datei(en) liegen noch im Altbestand "
                                           f"akten/{r.akte_key}/dokumente/",
                           "erst nach der Übernahme ins Archiv zählen sie für die Akte und die Fehlliste",
                           f"'{LegacyBacklog.COMMAND}' (einmalig; danach zeigt die Fehlliste die echten Lücken)")

    def _for(self, r: AkteRecord, docs: AkteDocuments, context: MissingContext) -> list[MissingItem]:
        hint = context.search_hint(r)
        file_it = f"; ablegen: 'papierkram dokumente intake <Datei> --akte {r.akte_key}'"
        items = []
        if not docs.tagged(*self.POLICY_TAGS):
            items.append(MissingItem(80, r.akte_key, "Police / Vertrag",
                                     "Nachweis, was vereinbart ist (Leistungen, Laufzeit, Beitrag)",
                                     f"Mail des Anbieters zum Vertragsbeginn ({hint}), Kundenportal, Papierordner"
                                     + file_it))
        if r.status == "active" and not self._premium_proof(r, docs, context.today):
            items.append(MissingItem(78, r.akte_key, f"Beleg für den Beitrag {context.today.year}",
                                     "aktueller Preis ist die Grundlage jedes Vergleichs und jeder Kündigung",
                                     f"Beitragsrechnung, meist im Nov./Dez. des Vorjahres ({hint}), Kundenportal"
                                     + file_it))
        if not docs.tagged(*self.TERMS_TAGS) and r.status == "active":
            items.append(MissingItem(50, r.akte_key, "Vertragsbedingungen (AVB/AGB)",
                                     "Kündigungs-, Leistungs- und Anpassungsregeln nachlesen",
                                     "Anlage zur Police oder zum Antrag; sonst Website des Anbieters (Tarifstand "
                                     "zum Vertragsbeginn)" + file_it))
        for name in r.source_documents():
            if docs.resolve(name) is None:
                items.append(MissingItem(40, r.akte_key, f"Datei {name}", "akte.toml nennt sie als Quelle",
                                         "schon im Archiv, aber ohne diese Akte? 'papierkram dokumente suche …', dann "
                                         f"'papierkram dokumente akte <ref> {r.akte_key}'; sonst quelle in akte.toml "
                                         "korrigieren" + file_it))
        return items

    def _premium_proof(self, r: AkteRecord, docs: AkteDocuments, today: dt.date) -> bool:
        """the current premium names a document of the Akte, or a policy/invoice is recent enough
        (by its document date; a document without one does not count)"""
        current = r.current_premium(today)
        if current is not None and docs.resolve(current.source_document) is not None:
            return True
        recent = today - dt.timedelta(days=self.RECENT_DAYS)
        return any(d.document_date and d.document_date >= recent for d in docs.tagged(*self.PREMIUM_TAGS))
