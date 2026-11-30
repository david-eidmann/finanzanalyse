"""Invented report data in the contract of `papierkram report --json` (shared by the renderer tests)."""
from __future__ import annotations

import copy


class ReportFixture:
    @classmethod
    def full(cls) -> dict:
        data = copy.deepcopy(cls._FULL)
        for finding in data["findings"]:
            if finding["evidence"] is None:
                finding["evidence"] = cls._evidence(min(finding["evidence_total"], 8))
        return data

    @classmethod
    def empty(cls) -> dict:
        return {
            "title": "Finanzbericht", "generated_at": "2026-11-27T10:15:00", "today": "2026-11-27",
            "summary": {"findings": 0, "annual_effect_cents": 0, "recurring_series": 0,
                        "recurring_annual_cents": 0, "unclear_share_count": 0.0,
                        "unclear_share_volume": 0.0},
            "findings": [], "recurring": [],
            "insurance": {"annual_total_cents": 0, "contracts": [], "checklist": [], "note": "Keine Daten."},
            "position": {"period": {"from": "2025-12-01", "to": "2026-11-30", "months": 12},
                         "figures": [], "months": [], "categories": [], "loan": None, "depot": None},
            "coverage": {"accounts": [],
                         "categorized": {"bookings": 0, "unclear": 0, "share_count": 0.0,
                                         "volume_cents": 0, "unclear_volume_cents": 0, "share_volume": 0.0},
                         "notes": []},
        }

    @staticmethod
    def _evidence(n: int) -> list[dict]:
        return [{"id": 4700 + i, "date": f"2026-11-{10 - i:02d}", "amount_cents": -999,
                 "account": "Girokonto", "counterparty": "Streamfix GmbH", "purpose": f"Beitrag Nr. {i}"}
                for i in range(n)]

    _FULL = {
        "title": "Finanzbericht", "generated_at": "2026-11-27T10:15:00", "today": "2026-11-27",
        "summary": {"findings": 4, "annual_effect_cents": 123400, "recurring_series": 4,
                    "recurring_annual_cents": 1234500, "unclear_share_count": 0.04,
                    "unclear_share_volume": 0.02},
        "findings": [
            {"key": "decided:1", "kind": "abo", "kind_label": "Abo / Mitgliedschaft",
             "title": "Entschiedenes Streaming-Abo", "detail": "Seit 2023 monatlich 9,99 EUR.",
             "annual_effect_cents": 11988, "confidence": 0.9, "score": 5000,
             "action": "Nichts zu tun.", "counterparty": "Streamfix GmbH", "akte_key": None,
             "decision": "gewollt", "evidence_total": 1, "evidence": [
                 {"id": 1, "date": "2026-11-02", "amount_cents": -999, "account": "Girokonto",
                  "counterparty": "Streamfix GmbH", "purpose": "Beitrag"}]},
            {"key": "abo:cid:DE98ZZZ0999", "kind": "abo", "kind_label": "Abo / Mitgliedschaft",
             "title": "Fitnessstudio-Beitrag seit Jahren unverändert", "detail": "Monatlich 29,90 EUR seit 2021.",
             "annual_effect_cents": 35880, "confidence": 0.8, "score": 9590,
             "action": "Kündigung prüfen: wird das Studio noch genutzt?", "counterparty": "Fitwell Club",
             "akte_key": "abo/fitwell", "decision": None, "evidence_total": 14, "evidence": None},
            {"key": "preis:7", "kind": "preiserhoehung", "kind_label": "Preiserhöhung",
             "title": "Strom: Abschlag um 25 % gestiegen", "detail": "Abschlag stieg von 79 auf 99 EUR.",
             "annual_effect_cents": 24000, "confidence": 0.55, "score": 7000,
             "action": "Tarife vergleichen.", "counterparty": None, "akte_key": "strom/stadtwerk",
             "decision": None, "evidence_total": 2, "evidence": None},
            {"key": "unklar:3", "kind": "unklar", "kind_label": "Unklare Zahlung",
             "title": "Mehrfach gleicher Betrag ohne Zweck", "detail": "Drei Buchungen ohne Verwendungszweck.",
             "annual_effect_cents": None, "confidence": 0.3, "score": 100,
             "action": "Gunnar fragen: Wofür war das?", "counterparty": "Muster Handels KG", "akte_key": None,
             "decision": None, "evidence_total": 3, "evidence": None},
        ],
        "recurring": [
            {"key": "r1", "counterparty": "Fitwell Club", "via": None, "category": "Freizeit/Sport",
             "fixed": True, "direction": "debit", "interval_months": 1, "interval_label": "monatlich",
             "typical_cents": 2990, "annual_cents": 35880, "amount_kind": "fixed",
             "first_seen": "2021-01-02", "last_seen": "2026-11-02", "next_expected": "2026-12-02",
             "status": "active", "status_label": "läuft", "count": 70, "akte_key": "abo/fitwell",
             "price_steps": []},
            {"key": "r2", "counterparty": "Streamfix GmbH", "via": "PayPal", "category": "Abos/Streaming",
             "fixed": True, "direction": "debit", "interval_months": 1, "interval_label": "monatlich",
             "typical_cents": 999, "annual_cents": 11988, "amount_kind": "stepped",
             "first_seen": "2023-01-02", "last_seen": "2026-11-02", "next_expected": "2026-12-02",
             "status": "new", "status_label": "neu", "count": 47, "akte_key": None,
             "price_steps": [{"date": "2025-01-02", "old_cents": 799, "new_cents": 999, "pct": 25.0,
                              "pct_per_year": 11.8},
                             {"date": "2026-01-02", "old_cents": 999, "new_cents": 1099, "pct": 10.0,
                              "pct_per_year": None}]},
            {"key": "r3", "counterparty": "Stadtwerk Strom", "via": None, "category": "Wohnen/Energie",
             "fixed": False, "direction": "debit", "interval_months": 1, "interval_label": "monatlich",
             "typical_cents": 9900, "annual_cents": 118800, "amount_kind": "variable",
             "first_seen": "2020-03-01", "last_seen": "2026-09-01", "next_expected": None,
             "status": "overdue", "status_label": "überfällig", "count": 80, "akte_key": None,
             "price_steps": []},
            {"key": "r4", "counterparty": "Altes Magazin", "via": None, "category": "Abos/Zeitschriften",
             "fixed": True, "direction": "debit", "interval_months": 12, "interval_label": "jährlich",
             "typical_cents": 5000, "annual_cents": 5000, "amount_kind": "fixed",
             "first_seen": "2019-05-05", "last_seen": "2024-05-05", "next_expected": None,
             "status": "ended", "status_label": "beendet", "count": 6, "akte_key": None, "price_steps": []},
            {"key": "r5", "counterparty": "Beispiel AG", "via": None, "category": "Einkommen/Gehalt",
             "fixed": True, "direction": "credit", "interval_months": 1, "interval_label": "monatlich",
             "typical_cents": 400000, "annual_cents": 4800000, "amount_kind": "fixed",
             "first_seen": "2022-01-31", "last_seen": "2026-10-30", "next_expected": "2026-11-30",
             "status": "active", "status_label": "läuft", "count": 58, "akte_key": None, "price_steps": []},
        ],
        "insurance": {
            "annual_total_cents": 345600,
            "contracts": [
                {"name": "Musterversicherung Kfz", "kind_label": "Kfz", "annual_cents": 190775,
                 "interval_label": "jährlich", "last_paid": "2026-01-02", "akte_key": "versicherung/kfz",
                 "status_label": "läuft", "deadline": "2026-12-26",
                 "deadline_text": "Kündigung bis zu diesem Tag möglich", "note": None},
                {"name": "Beispiel Haftpflicht", "kind_label": "Privathaftpflicht", "annual_cents": 154825,
                 "interval_label": "jährlich", "last_paid": None, "akte_key": None,
                 "status_label": "läuft", "deadline": None, "deadline_text": None, "note": "Beitrag geschätzt"},
            ],
            "checklist": [
                {"label": "Privathaftpflicht", "status": "erkannt", "source": "Buchung Beispiel Haftpflicht"},
                {"label": "Berufsunfähigkeit", "status": "nicht erkannt", "source": "keine Zahlung gefunden"},
            ],
            "note": "Das ist eine Übersicht der erkannten Zahlungen, keine Beratung.",
        },
        "position": {
            "period": {"from": "2025-12-01", "to": "2026-11-30", "months": 12},
            "figures": [
                {"key": "savings_rate", "label": "Sparquote", "value_text": "18 %",
                 "period_text": "12/2025 - 11/2026", "coverage_text": "Ein Konto ab 03/2026 vollständig.",
                 "parts": [{"label": "Einkommen pro Monat", "value_text": "4.321,00 €"},
                           {"label": "Ausgaben pro Monat", "value_text": "3.543,00 €"}]},
                {"key": "buffer", "label": "Rücklage", "value_text": "3,2 Monate",
                 "period_text": "Stand 27.11.2026", "coverage_text": "", "parts": []},
            ],
            "months": [
                {"month": "2026-09", "income_cents": 400000, "spending_cents": 310000,
                 "principal_cents": 149000, "invested_cents": 5000},
                {"month": "2026-10", "income_cents": 400000, "spending_cents": 250000,
                 "principal_cents": 149000, "invested_cents": 5000},
            ],
            "categories": [
                {"category": "Lebensmittel", "kind": "expense", "total_cents": 600000,
                 "monthly_cents": 50000, "share": 0.21},
                {"category": "Gehalt", "kind": "income", "total_cents": 4800000,
                 "monthly_cents": 400000, "share": 0.9},
            ],
            "loan": {"label": "Darlehen Musterbank", "balance_cents": -12715539, "balance_date": "2026-10-30",
                     "instalment_cents": 153259,
                     "rows": [{"year": 2026, "months": 10, "interest_cents": 400000,
                               "principal_cents": 1490000, "interest_share": 0.21}],
                     "note": "Zinsen aus Kontoauszügen abgeleitet."},
            "depot": {"value_cents": 4086394, "date": "2026-11-27", "largest_name": "Welt-ETF Muster",
                      "largest_share": 0.58,
                      "shares": [{"label": "Breite ETFs", "share": 0.92}, {"label": "Einzelaktien", "share": 0.02}],
                      "positions": [{"name": "Welt-ETF Muster", "kind": "ETF", "value_cents": 2351800,
                                     "share": 0.58}],
                      "note": "Kurswerte aus der Depotübersicht."},
        },
        "coverage": {
            "accounts": [{"label": "Girokonto Musterbank 123", "kind": "giro", "from": "2022-08-30",
                          "to": "2026-11-25", "bookings": 2401, "complete_from": "2024-03-01",
                          "balance_text": "1.234,56 € am 27.11.2026", "notes": ["Lücke im Juli 2023"]},
                         {"label": "Tagesgeld Muster", "kind": "savings", "from": "2023-01-01",
                          "to": "2026-11-01", "bookings": 40, "complete_from": None,
                          "balance_text": None, "notes": []}],
            "categorized": {"bookings": 2497, "unclear": 80, "share_count": 0.03,
                            "volume_cents": 55000000, "unclear_volume_cents": 900000, "share_volume": 0.016},
            "notes": ["Nur Buchungen aus den importierten Konten."],
        },
    }
