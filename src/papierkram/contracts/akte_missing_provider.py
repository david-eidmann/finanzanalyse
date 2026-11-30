"""Fehlliste, master data: what akte.toml of each Akte does not say yet (documents are checked by
documents.DocumentMissingProvider)."""
from __future__ import annotations

from .akte_record import AkteRecord
from .contract_term import ContractTerm
from .missing_context import MissingContext
from .missing_item import MissingItem
from .missing_provider import MissingProvider

_TERMS_WHERE = ("Versicherungsbedingungen/AGB, Abschnitt Kündigung oder Vertragsdauer; oft auch im Antrag "
                "oder auf der Police")


class AkteMissingProvider(MissingProvider):
    name = "Stammdaten"

    def items(self, context: MissingContext) -> list[MissingItem]:
        result = []
        for record in context.akten:
            result += self._for(record, context)
        return result

    def _for(self, r: AkteRecord, context: MissingContext) -> list[MissingItem]:
        key = r.akte_key
        if not r.has_toml:
            return [MissingItem(100, key, "akte.toml fehlt",
                                "ohne Stammdaten keine Fristen, keine Beiträge, keine Zuordnung der Buchungen",
                                f"'papierkram akten new {key}' legt die Vorlage an; Angaben aus Police oder Rechnung")]
        if r.status in ("topic", "ended"):
            return []
        items = []
        active = r.status == "active"
        t = r.term

        def add(priority, what, why, where):
            items.append(MissingItem(priority, key, what, why, where))

        if not r.provider:
            add(95, "Anbieter", "wer der Vertragspartner ist (Kündigung, Zuordnung der Buchungen)",
                "Briefkopf jeder Rechnung oder Police")
        if active and t.notice is None and not t.notice_text:
            add(90, "Kündigungsfrist", "ohne sie keine Kündigungserinnerung", _TERMS_WHERE)
        if active and t.first_term_end is None:
            add(88, "Laufzeit (erstes_ende oder beginn + dauer)", "daraus folgt der nächste Kündigungstermin",
                "Police oder Antrag: Beginn und Ablauf")
        if active and t.renewal_kind is None:
            add(86, "Verlängerung (z. B. 12 Monate, unbefristet, keine)",
                "bestimmt alle späteren Kündigungstermine", _TERMS_WHERE)
        if not r.contract_number:
            add(75, "Vertragsnummer", "jede Kündigung und Rückfrage braucht sie; findet die Mails zur Akte",
                "Betreff oder Kopf der Schreiben des Anbieters")
        if not r.payees:
            add(70, "Zahlungsempfänger (IBAN, Gläubiger-ID oder Namensmuster)",
                "verknüpft die Akte mit den Buchungen (tatsächlich gezahlte Beiträge)",
                "Rechnung: Bankverbindung des Anbieters; Kontoauszug: Gläubiger-ID der Lastschrift")
        if not r.premiums:
            add(65, "Beitrag", "Kosten der Akte; Vergleich mit den Buchungen deckt Erhöhungen auf",
                f"letzte Beitragsrechnung ({context.search_hint(r)})")
        if r.payment_interval_months is None:
            add(60, "Zahlweise ([zahlung] intervall)", "rechnet Beiträge auf das Jahr um",
                "Rechnung oder Police: 'Sie zahlen jährlich/monatlich'")
        if t.start is None:
            add(55, "Vertragsbeginn", "Mindestlaufzeit und Kündigungstermine hängen daran",
                "Police oder Antrag: 'Beginn'")
        items += self._premium_gaps(r, context)
        return items

    @staticmethod
    def _premium_gaps(r: AkteRecord, context: MissingContext) -> list[MissingItem]:
        """yearly renewing contracts restate the premium every year: missing years are gaps"""
        t = r.term
        if not r.premiums or t.renewal_kind != ContractTerm.RENEWS or t.renewal.months != 12:
            return []
        years = {p.valid_from.year for p in r.premiums}
        gaps = [y for y in range(min(years), context.today.year + 1) if y not in years]
        if not gaps:
            return []
        label = ", ".join(str(y) for y in gaps)
        return [MissingItem(30, r.akte_key, f"Beitrag {label}",
                            "lückenloser Beitragsverlauf zeigt, wann und warum es teurer wurde",
                            "Beitragsrechnung kommt meist im Nov./Dez. des Vorjahres: Mail-Anhang "
                            f"({context.search_hint(r)}), Papierpost, Kundenportal, sonst Kontoauszug")]
