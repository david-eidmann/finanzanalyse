"""preiserhoehung: an upward price step within the last 18 months on a running debit series of a fixed
cost category (insurance, energy, telecom, subscription ...). Effect: the extra cost per year.
A yearly energy series is the annual settlement (consumption, not price): the advance payments show
a price change instead."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class PreiserhoehungDetector(FindingDetector):
    kind = "preiserhoehung"
    MONTHS = 18
    CONFIDENCE = 0.9
    SETTLEMENT_ROLES = ("energie",)
    SPREAD_MIN_DAYS = 400          # the change per year is worth naming only when the old price held longer

    def findings(self) -> list[Finding]:
        first, _ = self.window(self.MONTHS)
        result = []
        for s in self.running_debit_series():
            category = self.run.series_category(s)
            if not category.fixed or (category.role in self.SETTLEMENT_ROLES and s.interval_months >= 12):
                continue
            steps = [p for p in s.price_steps if p.new_cents > p.old_cents and p.date >= first]
            if not steps:
                continue
            step = steps[-1]
            effect = (step.new_cents - step.old_cents) * 12 // s.interval_months
            per_year = step.pct_per_year
            detail = (f"Erste Abbuchung zum neuen Betrag am {self.date(step.date)}; "
                      f"{self.money(step.old_cents)} → {self.money(step.new_cents)} {s.interval_label}")
            if per_year is not None and step.held_days >= self.SPREAD_MIN_DAYS:
                detail += (f", der alte Betrag galt {step.held_days // 30} Monate "
                           f"(entspricht {self.pct(per_year)} pro Jahr)")
            detail += f". {len(s.bookings)} Abbuchungen seit {self.month(s.first_seen)}."
            earlier = self.earlier_parts(s)
            if earlier:
                before = max(earlier, key=lambda t: t.last_seen)
                detail += (f" Davor {self.money(before.typical_cents)} {before.interval_label} bis "
                           f"{self.month(before.last_seen)}.")
            akte = self.run.series_akte(s)
            deadline = self.deadline(akte)
            if deadline:
                action = f"Behalten oder kündigen? {deadline[1]}."
            elif akte:
                action = (f"Löst die Erhöhung ein Sonderkündigungsrecht aus? Schreiben suchen und in der Akte "
                          f"{akte} als [[termin]] eintragen.")
            else:
                action = f"Liegt das Schreiben zur Erhöhung vor? Suchen: papierkram mail search {self._word(s)}."
            result.append(Finding(
                key=f"{self.kind}:{s.key}@{step.date:%Y-%m}", kind=self.kind,
                title=(f"{self.name(s.counterparty)}: {self.pct(step.pct)} seit {self.month(step.date)} "
                       f"(+{self.money(effect)} pro Jahr, jetzt {self.money(s.annual_cents)})"),
                detail=detail, annual_effect_cents=effect, confidence=self.CONFIDENCE, action=action,
                booking_ids=self.newest_first(s.bookings), counterparty=s.counterparty.name, akte_key=akte,
                alt_keys=self.series_alt_keys(self.kind, s, f"@{step.date:%Y-%m}")))
        return result

    @staticmethod
    def _word(series) -> str:
        words = [w for w in series.counterparty.name.split() if len(w) > 2]
        return words[0] if words else series.counterparty.name
