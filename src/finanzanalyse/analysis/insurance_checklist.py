"""Which kinds of insurance the data shows (docs/analysis.md, "Versicherungen"). A statement about the
data, never advice: 'erkannt' = a payment series or an Akte of that kind exists, 'nicht erkannt' =
the imported accounts and the Akten show none (it may be paid from another account or by an employer)."""
from __future__ import annotations


class InsuranceChecklist:
    # insurance_kind (regeln/kategorien.toml 'versicherungsart') -> German label
    KIND_LABELS = {"haftpflicht": "Privathaftpflicht", "bu": "Berufsunfähigkeit", "hausrat": "Hausrat",
                   "wohngebaeude": "Wohngebäude", "risikoleben": "Risikoleben", "kfz": "Kfz",
                   "rechtsschutz": "Rechtsschutz", "kranken": "Kranken-Zusatz", "unfall": "Unfall",
                   "leben": "Lebensversicherung", "reise": "Reise", "tier": "Tier"}
    CHECKED = ("haftpflicht", "bu", "hausrat", "wohngebaeude", "risikoleben", "kfz", "rechtsschutz", "kranken",
               "unfall")
    # first word of an Akte's 'art' (akte.toml, e.g. 'kfz_haftpflicht') -> insurance_kind
    AKTE_STEMS = {"haftpflicht": "haftpflicht", "privathaftpflicht": "haftpflicht", "phv": "haftpflicht",
                  "bu": "bu", "berufsunfaehigkeit": "bu", "hausrat": "hausrat", "wohngebaeude": "wohngebaeude",
                  "gebaeude": "wohngebaeude", "risikoleben": "risikoleben", "kfz": "kfz", "auto": "kfz",
                  "rechtsschutz": "rechtsschutz", "kranken": "kranken", "krankenzusatz": "kranken",
                  "zahnzusatz": "kranken", "unfall": "unfall", "leben": "leben", "lebensversicherung": "leben",
                  "reise": "reise", "tier": "tier"}
    RECOGNISED, NOT_RECOGNISED = "erkannt", "nicht erkannt"
    UNKNOWN_KIND_LABEL = "Art unbekannt"

    @classmethod
    def kind_of_akte(cls, art: str | None) -> str | None:
        if not art:
            return None
        return cls.AKTE_STEMS.get(art.split("_", 1)[0])

    @classmethod
    def label(cls, kind: str | None) -> str:
        return cls.KIND_LABELS.get(kind, cls.UNKNOWN_KIND_LABEL) if kind else cls.UNKNOWN_KIND_LABEL

    def __init__(self, by_series: dict[str, str], by_akte: dict[str, str]):
        """by_series: insurance_kind -> name of a payee paid in a series of that kind;
        by_akte: insurance_kind -> key of an active Akte of that kind"""
        self.by_series, self.by_akte = by_series, by_akte

    def items(self) -> list[dict]:
        result = []
        for kind in self.CHECKED:
            if kind in self.by_series:
                status, source = self.RECOGNISED, f"Zahlungen an {self.by_series[kind]}"
            elif kind in self.by_akte:
                status, source = self.RECOGNISED, f"Akte {self.by_akte[kind]}"
            else:
                status, source = self.NOT_RECOGNISED, "keine Zahlung und keine Akte dieser Art in den Daten"
            result.append({"label": self.KIND_LABELS[kind], "status": status, "source": source})
        return result
