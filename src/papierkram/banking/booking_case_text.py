"""German lines for Gunnar from the cases of BookingCases (the evidence is the same as in --json)."""
from __future__ import annotations

from ..core.money import Money


class BookingCaseText:
    RAW_CHARS = 160

    def lines(self, case: dict) -> list[str]:
        b = case["booking"]
        if case["kind"] == "unconfirmed":
            head = (f"Fall {case['case']}: Buchung {b['id']} ({case['account']}) fehlt in "
                    f"{', '.join(case['missing_in'])}, obwohl der Export ihren Tag abdeckt")
        else:
            head = (f"Fall {case['case']}: Buchungen {b['id']} und {case['candidates'][0]['id']} ({case['account']}), "
                    "gleicher Tag und Betrag, keine Datei führt beide")
        out = [head, *self._booking(b)]
        for c in case["candidates"]:
            out += ["  dieselbe Zahlung?" if case["kind"] == "unconfirmed" else "  zweite Buchung:", *self._booking(c)]
        out += self._hints(case)
        return out

    def _booking(self, b: dict) -> list[str]:
        out = [f"    [{b['id']}] {b['booking_date']}  {Money.format(b['amount_cents'])}  {b['booking_text']}  "
               f"{(b['counterparty_name'] or '')}  {b['purpose'][:80]}"]
        for r in b["rows"]:
            raw = r["raw"].replace("\n", " ")
            out.append(f"      {r['file']} ({r['format']}, {r['period'][0]}..{r['period'][1]}) Zeile {r['line']}: "
                       f"{raw[:self.RAW_CHARS]}")
        return out

    @staticmethod
    def _hints(case: dict) -> list[str]:
        b = case["booking"]
        if case["kind"] == "unconfirmed":
            hints = [f"  -> dieselbe Zahlung: 'papierkram booking merge {b['id']} {c['id']}'" for c in case["candidates"]]
            return hints + [f"  -> echt, nur in dem Export nicht aufgeführt: 'papierkram booking confirm {b['id']}'"]
        other = case["candidates"][0]["id"]
        return [f"  -> dieselbe Zahlung: 'papierkram booking merge {b['id']} {other}'",
                f"  -> zwei Zahlungen: 'papierkram booking confirm {b['id']} {other}'"]
