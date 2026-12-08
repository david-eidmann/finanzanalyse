"""Commands of the cards module (docs/modules.md, docs/karten.md)."""

_C = "papierkram.cards.commands"

COMMANDS = [
    ("karten liste", f"{_C}.karten_liste_command:KartenListeCommand",
     "alle Karten (Personen, Konten) mit Kürzel"),
    ("karten zeigen", f"{_C}.karten_zeigen_command:KartenZeigenCommand",
     "eine Karte ganz oder ein Feld in Formularschreibweise (--feld, --format)"),
    ("karten neu", f"{_C}.karten_neu_command:KartenNeuCommand",
     "Karte anlegen: karten neu person|konto KUERZEL feld=wert …"),
    ("karten setzen", f"{_C}.karten_setzen_command:KartenSetzenCommand",
     "Felder einer Karte setzen oder löschen (feld=)"),
    ("karten entfernen", f"{_C}.karten_entfernen_command:KartenEntfernenCommand",
     "Karte löschen (Vorschau, erst mit --ja)"),
    ("karten konten-abgleich", f"{_C}.karten_konten_abgleich_command:KartenKontenAbgleichCommand",
     "Kontokarten aus der Datenbank anlegen und nachführen (--dry-run)"),
    ("karten suche", f"{_C}.karten_suche_command:KartenSucheCommand",
     "welche Personen und Konten kommen in einem Text vor"),
]
