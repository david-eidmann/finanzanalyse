# Banking

Das Modul `banking` liest Kontoexporte der Banken ein und legt daraus Buchungen (`bank_transaction`) ab.
Tabellen: siehe `docs/data_model.md`. Befehle: `finanz import`, `finanz status`.

## Formate

Das Format wird aus der Kopfzeile erkannt, nie geraten. Jede Datei passt zu genau einem Format.

| Kennung (`import_file.format`) | Quelle | Hinweis |
|---|---|---|
| `sparkasse_camt_csv` | Sparkasse, CSV-CAMT, 17 oder 18 Spalten | Vollständigstes Format (Referenzen, Gläubiger-ID, Mandat). Rang 30. |
| `sparkasse_short_csv` | Sparkasse, kurzes CSV, 12 Spalten mit IBAN | Weniger Felder, oft gefiltert exportiert (siehe unten). Rang 20. |
| `consorsbank_umsatz_csv` | Consorsbank, Umsatzübersicht (CSV) | Abschnitte "Allgemeine Informationen", "Kontostand", "Kontoumsätze". Rang 30. |

- Das alte Sparkasse-Format mit 11 Spalten (Kontonummer/BLZ statt IBAN) wird abgelehnt, mit dem Hinweis, als
  "CSV-CAMT" neu zu exportieren.
- Unbekannte Dateien führen zu einem Fehler mit der Liste der unterstützten Formate. Beim Import aus dem Eingang
  bleiben sie dort liegen.
- Eine Sparkasse-Datei muss genau ein Konto enthalten. Vorgemerkte Umsätze ("Umsatz vorgemerkt") werden gezählt,
  aber nie gespeichert.
- Der PDF-Kontoauszug folgt (eigener Importer mit Rang 10; die Felder `statement_year`/`statement_no` in
  `import_file` sind dafür schon vorgesehen).

### Gefilterte Exporte

Hat eine Sparkasse-Datei mindestens 20 Zeilen und keine einzige Gutschrift, gilt sie als "nur Belastungen"
(`content_filter = debits_only`) und der Import warnt. Das kurze 12-Spalten-Format ist oft so gefiltert, weil der
Export einen Filter auf die Umsatzart erlaubt. Solche Zeiträume gelten später als nicht vollständig abgedeckt.

## Konten

- Ein Konto wird beim ersten Import einer Datei angelegt und danach über **Bank + Kontonummer** erkannt, nicht über
  die IBAN. Grund: Die Sparkassen-Fusion hat die Giro-IBAN geändert, die Kontonummer blieb gleich.
- `account_iban` hält alle IBANs, unter denen ein Konto je auftrat (erstmals/zuletzt gesehen); `account.iban` ist
  die mit dem jüngsten Datum. `finanz status` zeigt frühere IBANs an. Gehört eine IBAN schon zu einem anderen
  Konto, wird die Datei abgelehnt.
- Art (`account.kind`):
  - `giro`: Sparkasse-Konto ohne Darlehensmerkmale.
  - `loan`: Sparkasse-Konto, in dem `DARLEHENSZINSEN` gebucht wird oder dessen Verwendungszweck
    "Darl.-Leistung <eigene Nummer>" nennt.
  - `clearing`: Consorsbank-Verrechnungskonto. Die IBAN wird aus Bankleitzahl und Kontonummer berechnet, weil die
    Datei keine nennt.
  Passt die Art einer neuen Datei nicht zum angelegten Konto, wird sie abgelehnt.
- **Darlehen**: Aus dem Verwendungszweck der Ratenbuchung werden gelesen: "Saldo" (wird ein
  `balance_checkpoint`), "Tilgung" und "Zinsen" sowie der Leistungszeitraum (`loan_payment`, Migration 0100).
  Die Zinsbuchungen (`DARLEHENSZINSEN`) laufen zu einem Bank-Zinskonto und werden nicht als Umbuchung verknüpft.
  Weichen Zinsen laut Text vom Betrag ab, warnt der Import.

## Dedup-Regel und Herkunft

Dieselbe Buchung kommt aus mehreren, sich überlappenden Dateien. Sie darf nur einmal gespeichert werden, und zwar
unabhängig von der Import-Reihenfolge.

**Schlüssel**: `v1:<Buchungstag>:<Cent>:<n>`. Die Buchungen eines Kontos mit gleichem Tag und gleichem Betrag
belegen die Plätze n = 1, 2, ... Es steht **kein Text** im Schlüssel. Eindeutig ist (Konto, Schlüssel).

**Warum kein Text**: Reale Exporte desselben Kontos zeigten:
- Die Referenzspalten wechseln zwischen Exporten: Die Bank hat Werte von der Kundenreferenz in die Sammlerreferenz
  verschoben (hunderte Zeilen), BIC-Felder wurden leer, und einzelne Verwendungszwecke und IBANs sind später anders
  formatiert. Ein Textschlüssel hätte dieselbe Buchung doppelt angelegt.
- Vorgemerkte Umsätze erscheinen 1 bis 7 Tage später endgültig, aber mit **späterem Buchungstag**. Deshalb werden
  sie nie gespeichert; es entsteht keine Dublette mit falschem Datum.
- Umgekehrt fehlte in keinem neueren Export eine Buchung eines älteren.

**Zuordnung beim Import** (`BookingMatcher`): Die Zeilen einer Datei werden je (Tag, Betrag) mit den vorhandenen
Buchungen dieser Gruppe 1:1 gepaart:
1. gleicher Text (Fingerabdruck aus Buchungstext, Verwendungszweck, Name und IBAN der Gegenseite, nur
   Buchstaben/Ziffern, klein),
2. sonst nach größter Textähnlichkeit (Art `same_amount`),
3. der Rest sind neue Buchungen und bekommen den nächsten freien Platz.

Jede Dateizeile, die eine Buchung geliefert oder bestätigt hat, steht in `transaction_source` (mit Rohtext und
Art `new`/`same_text`/`same_amount`). So bleibt die Herkunft nachvollziehbar.

**Rang und Vorrang** (`ContentRank`): Welche Datei die Feldwerte einer Buchung liefert, entscheidet ein Rang aus
(1) Quellenart: manuell vor CSV-CAMT/Consorsbank (30) vor Sparkasse kurz (20) vor PDF (10), dann (2) **neuere
Datei gewinnt** (späteres Periodenende, dann späteres Exportdatum), zuletzt (3) Datei-Hash. Das ist eine
Gesamtordnung, daher ist das Ergebnis von der Import-Reihenfolge unabhängig (an realen Dateien in fünf
Reihenfolgen geprüft; ein zweiter Durchlauf ändert nichts).
- Hat die neue Datei höheren Rang: Ihre nicht leeren Felder ersetzen die gespeicherten, `source` und
  `import_file_id` wandern mit.
- Sonst füllt sie nur leere Felder (**Lückenfüllen**).
- Dieselbe Datei (gleicher SHA-256) erneut importieren ändert nichts; fehlt nur die Archivkopie, wird sie
  wiederhergestellt.

## Umbuchungen eigener Konten

Nach jedem Import verknüpft der `TransferLinker` Buchungen mit eigenen Konten (`transfer_account_id`), damit
Auswertungen sie nicht als Einnahme oder Ausgabe zählen. Eine Gegenseite gilt als eigenes Konto, wenn

- ihre IBAN eine bekannte IBAN eines eigenen Kontos ist (auch frühere), oder
- sie eine gültige deutsche IBAN mit Nummer eines eigenen Kontos und einer Bankleitzahl ist, unter der die Bank
  sonst bekannt ist (z. B. die alte Darlehens-IBAN vor der Fusion), oder
- sie nur eine Kontonummer nennt (Darlehensauszahlung: Nummer, Bankleitzahl in der BIC-Spalte oder gar nicht): dann
  zählt sie bei passender Bankleitzahl bzw. beim gleichen Institut.

Bereits verknüpfte Buchungen werden nicht überschrieben. Bei jedem Import werden auch ältere Buchungen
nachträglich verknüpft.

## Ablage der Rohdateien und Eingang

- Jede importierte Datei wird byteidentisch archiviert: `daten/bank/<bank>/<konto>/<von>_<bis>_<format>.csv`
  (bei Namenskollision `_2`, `_3`, ...). Original und Kopie werden nie verändert.
- Befehle:
  - `finanz import <Datei> [<Datei> ...]`: einzelne Dateien.
  - `finanz import --inbox`: alle Dateien direkt in `daten/inbox/`. Erfolgreich importierte Dateien werden dort
    gelöscht (die archivierte Kopie wird vorher geprüft); abgelehnte bleiben liegen und werden gemeldet.
  - Entweder Dateien oder `--inbox`, nicht beides.
  - `--json`: Ergebnis maschinenlesbar (für Agenten).
- Pro Datei wird gemeldet: Format, Konto, Zeilen, neue Buchungen, bereits bekannte, vorgemerkte (übersprungen),
  Warnungen. Rückgabewert 1, wenn eine Datei abgelehnt wurde.
- Jede Datei wird in einer Transaktion importiert: bei einem Fehler bleibt die Datenbank unverändert und die
  Archivkopie wird wieder entfernt.
- Nach einem Import neuer Dateien läuft die Sicherung, falls fällig.

## Export-Anleitung

Die genauen Menünamen können sich je nach Online-Banking-Version unterscheiden; sinngemäß:

**Sparkasse** (Online-Banking, Umsätze des Kontos):
1. Konto öffnen, Umsätze anzeigen, Export wählen.
2. Format "CSV-CAMT" wählen (nicht "CSV-MT940", nicht PDF). Das 12-Spalten-Kurzformat wird ebenfalls gelesen, ist
   aber ärmer.
3. **Keinen Filter auf die Umsatzart** setzen (sonst fehlen z. B. alle Gutschriften).
4. Einen **möglichst langen Zeitraum** wählen. Überlappung ist unproblematisch.
5. Datei nach `daten/inbox/` legen und `finanz import --inbox` ausführen.

**Consorsbank** (Verrechnungskonto):
1. Verrechnungskonto öffnen, Umsätze, Zeitraum wählen, Export als CSV "Umsatzübersicht".
2. Wieder in den Eingang legen und importieren.
3. Der Kontostand in der Datei gilt nur für das Exportdatum; für den Saldenabgleich braucht es Exporte an
   verschiedenen Tagen.

Darlehenskonten der Sparkasse werden wie Girokonten exportiert (CSV-CAMT); der Saldo steckt im Verwendungszweck
der Raten.

## Was `finanz status` meldet

Je Konto (Depots gehören zum Depot-Modul und fehlen hier); `--json` liefert dieselben Angaben maschinenlesbar,
zusätzlich die Liste der Dateien im Eingang.

- **Buchungen**: Zeitraum (erste bis letzte Buchung), Anzahl, Zahl der Dateien, Zeitpunkt des letzten Imports,
  frühere IBANs.
- **Überlappung**: Dateizeilen, die als bereits bekannt erkannt wurden, davon mit abweichendem Text. Hohe Werte
  sind normal, wenn sich Exporte überschneiden.
- **Umbuchungen** mit eigenen Konten (Anzahl).
- **Abdeckung** aus den Dateizeiträumen:
  - "Vollständig abgedeckt": Zeiträume ungefilterter Dateien.
  - "Mögliche Lücke": zwischen zwei vollständigen Zeiträumen hat keine Datei Buchungen; entweder fehlt ein Export
    oder es gab keine Umsätze.
  - "nur aus gefiltertem Export": nur Belastungen vorhanden, Gutschriften fehlen; Kontoauszüge (PDF) bzw. ein
    ungefilterter Export ergänzen.
- **Monate ohne Buchung** zwischen erster und letzter Buchung.
- **Fehlende Kontoauszüge**: Lücken in den Auszugsnummern (für PDF; eine fehlende Nummer 13 wird nie gemeldet).
- **Saldenabgleich**: Zwischen zwei bekannten Kontoständen müssen die Buchungen genau die Änderung ergeben.
  - "OK": alle Abschnitte stimmen auf den Cent.
  - "ABWEICHUNG": je Abschnitt erwartete Änderung, gebuchte Summe, Anzahl der Buchungen und Differenz; ebenso wenn
    am selben Tag verschiedene Kontostände vorliegen.
  - "kein Kontostand bekannt" bzw. "nur ein Kontostand": nicht prüfbar (Sparkasse-Girokonten liefern in der CSV
    keinen Saldo; bei Darlehen kommt er aus den Raten, bei Consorsbank aus dem Exportkopf).
  - **Rechnerischer Kontostand** vor der ersten Buchung (aus einem Kontostand zurückgerechnet) und Zahl der
    Buchungen nach dem letzten bekannten Kontostand ("noch ungeprüft").
- **Eingang**: Dateien, die in `daten/inbox/` warten, mit Hinweis auf `finanz import --inbox`.

Gibt es bei einem Konto eine Abweichung, endet `finanz status` mit einer Warnung (Rückgabewert bleibt 0).
