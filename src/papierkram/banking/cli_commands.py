"""Commands of the banking module beyond 'import' and 'status' (docs/modules.md)."""

_C = "papierkram.banking.commands"

COMMANDS = [
    ("booking cases", f"{_C}.booking_cases_command:BookingCasesCommand",
     "gemeldete Buchungen (fehlen in einem Export, unbelegte Gruppen) mit Belegen auflisten"),
    ("booking merge", f"{_C}.booking_merge_command:BookingMergeCommand",
     "zwei Buchungen sind dieselbe Zahlung: zusammenführen"),
    ("booking confirm", f"{_C}.booking_confirm_command:BookingConfirmCommand",
     "Buchung ist echt (eine Id) bzw. zwei verschiedene Zahlungen (zwei Ids)"),
    ("booking derive", f"{_C}.booking_derive_command:BookingDeriveCommand",
     "abgeleitete Tabellen neu berechnen (Darlehensraten, Umbuchungen, Entscheidungen)"),
    ("konto schliessen", f"{_C}.konto_schliessen_command:KontoSchliessenCommand",
     "ein Konto ist geschlossen: status wartet nicht mehr auf Dateien, der Import nimmt nichts danach"),
    ("konto oeffnen", f"{_C}.konto_oeffnen_command:KontoOeffnenCommand",
     "Schließung zurücknehmen: das Konto gilt wieder als offen"),
]
