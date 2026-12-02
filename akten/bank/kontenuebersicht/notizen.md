# Übersicht: welche Bankkonten leben und welche geschlossen sind

Stand: **02.12.2026** (geprüft aus `papierkram status`, Depotstand, Buchungen des Sparkassen-Girokontos und dem
Dokumentenarchiv). Nur Gunnars eigene Konten; Konten von Familienangehörigen und Dritten stehen nicht hier.
Kontonummern und Beträge stehen bewusst nicht im Repo.

| Konto (Bank, Art) | Im Programm | Stand | seit / geschlossen am | Akte |
|---|---|---|---|---|
| Sparkasse Darmstadt und Dieburg, Girokonto | „Girokonto“ | aktiv | Buchungen bis 25.11.2026 | `bank/sparkasse_girokonto` |
| Sparkasse / KfW, Darlehen Programm 261 | „Darlehen“ | aktiv | Buchungen bis 30.10.2026, Ende laut Plan 30.12.2031 | `bank/sparkasse_darlehen_kfw` |
| Consorsbank, Depot + Verrechnungskonto | „Depot“, „Verrechnungskonto“ | aktiv | Depotstand 27.11.2026, Buchungen bis 24.11.2026 | `bank/consorsbank_depot` |
| Raiffeisen-Volksbank Miltenberg, Geschäftskonto Staudengärtnerei | – | aktiv | Überweisung von dort am 24.11.2026 | `bank/staudengaertnerei_geschaeftskonto` |
| comdirect, Girokonto + Tagesgeld PLUS | – | geschlossen | Kündigung der Bank 19.12.2025, gelöscht (Bestätigung per 29.06.2026) | `bank/comdirect` |
| Volksbank Odenwald, Geschäftsguthaben | – | geschlossen | ausgezahlt 26.06.2025 (Buchung) | `bank/volksbank_odenwald_geschaeftsanteil` |
| Volksbank Odenwald, Kontokorrent | – | geschlossen | aufgelöst 13.10.2023 (Buchung) | `bank/volksbank_odenwald_kontokorrent` |
| Consorsbank, Gemeinschafts-Girokonto | – | geschlossen | gelöscht, Bestätigung 28.10.2022 | `bank/consorsbank_gemeinschaftskonto` |
| 1822direkt, Konto | – | geschlossen | Saldoausgleich wegen Auflösung 05.03.2021 (Buchung) | `bank/1822direkt` |
| MLP, CampusGirokonto (+ Sparkonto) | – | geschlossen | Auflösung 18.02.2021 (Buchung) | `bank/mlp_campusgirokonto` |
| ING, Girokonto + Extra-Konto | – | geschlossen | Extra-Konto gelöscht 11.01.2021, Girokonto-Löschung am 08.01.2021 zugesagt | `bank/ing` |
| Postbank, Giro plus | – | geschlossen | letzter Abschluss 15.10.2019, Saldo 0 (indirekt) | `bank/postbank_giro` |

## Ungeklärt (Fragen an Gunnar, keine eigene Akte)

- **Volksbank Odenwald, Sparkonto** (selbe Kundennummer wie das Kontokorrent): letzter Auszug vom 24.07.2023
  (Dividende 2022); die Dividende für 2023 kam 2024 schon direkt aufs Sparkassen-Girokonto. Keine Auflösung belegt –
  wurde es im Oktober 2023 mit dem Kontokorrent aufgelöst?
- **Amazon.de VISA Karte (Landesbank Berlin)**: Kreditkarte seit 2014, Kartenabrechnungen per Lastschrift vom
  Sparkassen-Girokonto, die letzte vom 04.12.2023 (Lastschrift 12.12.2023). Seitdem nichts mehr, kein Kündigungs-
  oder Schlussschreiben im Archiv. Ist die Karte beendet, oder gibt es einen Nachfolgevertrag?
- **PayPal**: Konto lebt (Lastschriften aufs Sparkassen-Girokonto bis 24.11.2026); kein Bankkonto im Sinne des
  Programms, daher keine Akte. Soll es eine bekommen?
- **Fonds/Depot über die Vermögensberatung**: Ein Rundschreiben von 2021 (`1739a56c`) ging an „Depot- und
  Fondspolicen-Kunden“. Ob Gunnar dort ein Fondsdepot hat, steht in keinem Papier.

## Hinweis zum Programm

Die Tabelle `account` hat die Spalten `opened_on`/`closed_on`, aber kein Code liest oder schreibt sie;
`papierkram status` weiß daher nicht, dass ein Konto geschlossen ist. Diese Übersicht ist bis dahin die Wahrheit.
