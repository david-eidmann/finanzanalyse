"""Commands of the analysis module beyond the pre-registered categorize and report (docs/modules.md)."""
_C = "finanzanalyse.analysis.commands"
COMMANDS = [
    ("findings", f"{_C}.findings_command:FindingsCommand",
     "Auffälligkeiten nach Jahreswirkung; mit Schlüssel: Belege einer Auffälligkeit, Entscheidung festhalten"),
    ("recurring", f"{_C}.recurring_command:RecurringCommand",
     "wiederkehrende Zahlungen: Intervall, Betrag, Jahreskosten, Preisstufen"),
]
