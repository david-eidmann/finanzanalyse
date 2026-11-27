"""Commands of the depot module (docs/modules.md)."""

_C = "finanzanalyse.depot.commands"

COMMANDS = [
    ("depot import", f"{_C}.depot_import_command:DepotImportCommand",
     "Depotübersicht (Consorsbank, Export 'Kompakt') importieren"),
    ("depot status", f"{_C}.depot_status_command:DepotStatusCommand",
     "Positionen, Werte und Entwicklung des letzten Depotstands"),
]
