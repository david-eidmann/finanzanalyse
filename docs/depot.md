# Depot

Das Modul `depot` liest die Depotübersicht von Consorsbank, speichert jeden Export als Stand
(Snapshot) und zeigt den letzten Stand samt Veränderung zum vorigen. Code: `src/papierkram/depot/`,
Migration: `0500_depot.sql`, Tests: `tests/depot/`.

## Export bei Consorsbank

Depotübersicht → Export, Ansicht **Kompakt**, als CSV. Der Dateiname lautet
`Depotübersicht_<Depotnummer>_Kompakt_<TT-MM-JJJJ>_<HH-MM>.csv`; die Ansicht steht also auch im Namen.
Eine genaue Menüfolge ist aus der Datei nicht ableitbar.

## Format "Depotübersicht Kompakt"

UTF-8 mit BOM, Trennzeichen `;`, deutsche Zahlen (`40.863,94`, Stückzahlen wie `102,38333`), Zeiten in
deutscher Ortszeit. Aufbau:

1. Kopf: `Depot;Inhaber;Portfolio Ansicht;Exportdatum` und eine Wertezeile (Depotnummer, Inhaber,
   Ansicht, `TT.MM.JJJJ, HH:MM:SS`).
2. Leerzeile, Abschnitt `Gesamtdepot`: Spaltenzeile und eine Wertezeile (Gesamtwert, Entwicklung seit Kauf
   in EUR und %, Entwicklung heute in EUR und %).
3. Abschnitt `Positionen`: Spaltenzeile (20 Spalten) und je Position eine Zeile: Name, WKN, Gattung,
   Stück/Nominal, Einstandskurs inkl. Nebenkosten, Einstandswert, Kurs, Datum/Uhrzeit und Handelsplatz des
   Kurses, Gesamtwert, Entwicklung heute und seit Kauf (absolut und %), jeweils mit Währungsspalte.

Die Ansicht wird aus dem Kopf erkannt. Jede andere als `Kompakt` (z. B. eine Detailansicht) wird mit einer
deutschen Fehlermeldung abgelehnt, ebenso abweichende Spaltenüberschriften. Alle Währungsspalten müssen
`EUR` sein (Prozent-Notierung oder Fremdwährung wird abgelehnt statt geraten). Eine WKN darf nur einmal
vorkommen. Die Datei enthält keine ISIN.

## Konsistenzprüfungen beim Import

Bei Verstoß bricht der Import mit Fallangabe ab, nichts wird gespeichert:

- Summe der Positionswerte = Gesamtdepotwert (Toleranz 1 Cent je Position).
- Einstandswert = Stück × Einstandskurs und Gesamtwert = Stück × Kurs (Toleranz 1 Cent plus die
  Rundung des genannten Stückpreises auf seine Nachkommastellen).

## Tabellen (Migration 0500)

Das Depot selbst ist eine Zeile in `account` (`kind = 'depot'`, `bank = 'Consorsbank'`,
`account_number` = Depotnummer, `storage_key = consorsbank/<depotnummer>`); sie wird beim ersten Import
angelegt. Jeder Export ist eine Zeile in `import_file` (`format = consorsbank_depot_kompakt`,
`row_count` = Positionen, `exported_at` = Exportzeit, keine Periode). Das Modul legt dort nur an
und liest; das ist dieselbe Dateiebene-Idempotenz (`sha256`) wie beim Banking.

| Tabelle | Inhalt |
|---|---|
| `security` | Wertpapier: `wkn` (eindeutig), `isin` (nullable, der Export liefert keine), `name` (wie zuerst geliefert), `kind` (Gattung wie geliefert: Aktie, ETF, Zertifikat, ...) |
| `depot_snapshot` | ein Stand je Export: `account_id`, `import_file_id` (eindeutig), `exported_at`, `total_value_cents`, `total_gain_cents` (seit Kauf), `total_today_cents` (heute), jeweils wie im Export genannt. Eindeutig je (`account_id`, `exported_at`). |
| `depot_position` | eine Zeile je Wertpapier und Stand: `quantity`, `cost_price_micro`, `cost_value_cents`, `price_micro`, `price_at`, `venue`, `value_cents`, `today_change_cents`, `gain_cents`. Eindeutig je (`snapshot_id`, `security_id`). |

Darstellung der Zahlen: Geld in ganzen Cent (`*_cents`, Integer). Stückpreise können mehr als zwei
Nachkommastellen haben (`91,056818`) und stehen exakt als Integer in Millionstel Euro (`*_micro`,
`91056818`). Stückzahlen sind exakter Dezimaltext mit Punkt (`"102.38333"`, `"144"`), nie Float.
Zeitangaben (`exported_at`, `price_at`) sind Ortszeit aus der Datei, `YYYY-MM-DDTHH:MM:SS` ohne Zone
(anders als `created_at`, das UTC ist). Prozentwerte werden nicht gespeichert, sondern bei der
Anzeige berechnet.

## Kommandos

```
papierkram depot import <datei...>            Export(e) einlesen
papierkram depot status [--depot NR] [--json] letzter Stand je Depot
```

`import` ist idempotent: dieselbe Datei (SHA-256) ein zweites Mal ändert nichts; ein neuerer Export
erzeugt einen neuen Stand. Eine andere Datei mit gleicher Depotnummer und gleicher Exportzeit wird
abgelehnt. Die Rohdatei wird unverändert nach `<Datenverzeichnis>/bank/consorsbank/<depotnummer>/`
kopiert. Nach einem Import läuft bei Bedarf die automatische Sicherung.

`status` zeigt je Position Stück, Einstandswert, Wert, Gewinn absolut und in %, Anteil am Depot,
dazu Summe und Tagesentwicklung. Gibt es einen früheren Stand, folgen die Gesamtveränderung und die
Positionen, deren Stückzahl oder Wert sich geändert hat (neu oder weg inklusive). `--json` liefert
dieselben Zahlen maschinenlesbar (Geld in Cent, Stückzahlen und Stückpreise als Text).

## Was dieser Export NICHT enthält

Käufe und Verkäufe (Datum, Stückzahl, Kurs), Gebühren und Steuern, Dividenden und Ausschüttungen, ISIN,
Kontostand des Verrechnungskontos. Das sind Momentaufnahmen des Bestands. Käufe, Verkäufe, Gebühren
und Ausschüttungen kommen über die Buchungen des Abwicklungskontos ins Banking-Modul; die Verknüpfung
mit den Depotständen ist ein späterer Schritt.
