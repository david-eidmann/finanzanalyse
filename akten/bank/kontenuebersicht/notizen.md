# Übersicht: welche Bankkonten leben und welche geschlossen sind

Stand: **03.12.2026** (geprüft aus `papierkram status`, Depotstand, Buchungen des Sparkassen-Girokontos, dem
Dokumentenarchiv und Gunnars Antworten vom 03.12.2026). Nur Gunnars eigene Konten; Konten von Familienangehörigen und
Dritten stehen nicht hier. Kontonummern stehen seit Gunnars Entscheidung vom 03.12.2026 in `vertragsnummer` der
jeweiligen Akte, sonst nirgends im Repo; IBANs, Kartennummern, Salden und Beträge stehen bewusst nicht im Repo.

| Konto (Bank, Art) | Im Programm | Stand | seit / geschlossen am | Akte |
|---|---|---|---|---|
| Sparkasse Darmstadt und Dieburg, Girokonto | „Girokonto“ | aktiv | Buchungen bis 25.11.2026 | `bank/sparkasse_girokonto` |
| Sparkasse / KfW, Darlehen Programm 261 | „Darlehen“ | aktiv | Buchungen bis 30.10.2026, Ende laut Plan 30.12.2031 | `bank/sparkasse_darlehen_kfw` |
| Consorsbank, Depot + Verrechnungskonto | „Depot“, „Verrechnungskonto“ | aktiv | Depotstand 27.11.2026, Buchungen bis 24.11.2026 | `bank/consorsbank_depot` |
| Raiffeisen-Volksbank Miltenberg, Geschäftskonto Staudengärtnerei | – (soll importiert werden, Gunnar 03.12.2026) | aktiv | Überweisung von dort am 24.11.2026 | `bank/staudengaertnerei_geschaeftskonto` |
| PayPal (Zahlungsdienst, kein Bankkonto) | – (nur Lastschriften auf dem Girokonto) | aktiv | Lastschriften bis 24.11.2026 | `bank/paypal` |
| comdirect, Girokonto + Tagesgeld PLUS | – | geschlossen | Kündigung der Bank 19.12.2025, gelöscht (Bestätigung per 29.06.2026) | `bank/comdirect` |
| Volksbank Odenwald, Geschäftsguthaben | – | geschlossen | ausgezahlt 26.06.2025 (Buchung) | `bank/volksbank_odenwald_geschaeftsanteil` |
| Landesbank Berlin, Amazon.de VISA Karte | – | beendet | letzte Abrechnung 04.12.2023; Ende laut Gunnar (03.12.2026), Tag nicht belegt | `bank/amazon_visa_lbb` |
| Volksbank Odenwald, Kontokorrent | – | geschlossen | aufgelöst 13.10.2023 (Buchung) | `bank/volksbank_odenwald_kontokorrent` |
| Volksbank Odenwald, Sparkonto | – | geschlossen | Oktober 2023 mit dem Kontokorrent (Gunnars Auskunft 03.12.2026) | `bank/volksbank_odenwald_sparkonto` |
| Consorsbank, Gemeinschafts-Girokonto | – | geschlossen | gelöscht, Bestätigung 28.10.2022 | `bank/consorsbank_gemeinschaftskonto` |
| 1822direkt, Konto | – | geschlossen | Saldoausgleich wegen Auflösung 05.03.2021 (Buchung) | `bank/1822direkt` |
| MLP, CampusGirokonto (+ Sparkonto) | – | geschlossen | Sparkonto aufgelöst 18.02.2021 (Buchung); Girokonto geschlossen laut Gunnar (03.12.2026), Tag offen | `bank/mlp_campusgirokonto` |
| ING, Girokonto + Extra-Konto | – | geschlossen | Extra-Konto gelöscht 11.01.2021, Girokonto-Löschung am 08.01.2021 zugesagt | `bank/ing` |
| Postbank, Giro plus | – | geschlossen | letzter Abschluss 15.10.2019, Saldo 0 (indirekt) | `bank/postbank_giro` |

Kein Fondsdepot über die Vermögensberatung (Gunnars Auskunft 03.12.2026).

## Offen

- **Postbank**: Hat Gunnar das Löschformular 2019 zurückgeschickt? (siehe `bank/postbank_giro`)

## Hinweis zum Programm

Die Tabelle `account` hat die Spalten `opened_on`/`closed_on`, aber kein Code liest oder schreibt sie;
`papierkram status` weiß daher nicht, dass ein Konto geschlossen ist. Diese Übersicht ist bis dahin die Wahrheit.
