"""darlehen: per loan account the interest and principal of the last 12 months and the remaining
balance. Effect: the interest per year. Instalments arrive on the loan account as credits (own
transfers), interest is booked there as a debit (role 'darlehen_zins')."""
from __future__ import annotations

from .account_coverage import AccountCoverage
from .finding import Finding
from .finding_detector import FindingDetector


class DarlehenDetector(FindingDetector):
    kind = "darlehen"
    CONFIDENCE = 1.0

    def findings(self) -> list[Finding]:
        return [f for c in self.run.coverage if c.kind == "loan" for f in self._loan(c)]

    def _loan(self, account: AccountCoverage) -> list[Finding]:
        own = [b for b in self.run.bookings if b.account_id == account.account_id and self.within(b)]
        if not own:
            return []
        interest = -sum(b.amount_cents for b in own if self.category(b).role == "darlehen_zins")
        paid = sum(b.amount_cents for b in own if b.amount_cents > 0)
        principal = paid - interest
        balance = account.balance
        parts = [f"Letzte 12 Monate ({self.window_text()}): Raten {self.money(paid)}, davon Zinsen "
                 f"{self.money(interest)}"]
        if paid > 0:
            parts[0] += f" ({round(interest * 100 / paid)} %) und Tilgung {self.money(principal)}"
        if balance is not None:
            parts.append(f"Restschuld {self.money(balance[1])} am {self.date(balance[0])}")
            if balance[1] and interest > 0:
                parts.append(f"Zinsen entsprechen rund {interest * 100 / abs(balance[1]):.1f} % der Restschuld"
                             .replace(".", ","))
        akten = {self.run.akte_links[b.id] for b in own if b.id in self.run.akte_links}
        akte = min(akten) if akten else None
        record = self.akten.get(akte) if akte else None
        if record is None:
            action = ("Wie lange läuft die Zinsbindung, und sind Sondertilgungen möglich? "
                      "Vertrag als Akte anlegen: papierkram akten new kredit/<name>.")
        elif record.term.first_term_end is None:
            action = f"Ende der Zinsbindung und Sondertilgungsrecht in die Akte {akte} eintragen?"
        else:
            action = (f"Zinsbindung endet {self.date(record.term.first_term_end)}: "
                      "Anschlussfinanzierung rechtzeitig klären.")
        title = f"{account.label}: {self.money(interest)} Zinsen in 12 Monaten"
        if balance is not None:
            title += f", Restschuld {self.money(balance[1])}"
        return [Finding(
            key=f"{self.kind}:{account.account_id}", kind=self.kind, title=title, detail="; ".join(parts) + ".",
            annual_effect_cents=max(interest, 0), confidence=self.CONFIDENCE, action=action,
            booking_ids=self.newest_first(own), counterparty=account.label, akte_key=akte)]
