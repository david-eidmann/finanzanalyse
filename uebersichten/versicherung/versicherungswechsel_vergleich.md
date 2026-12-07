# Versicherungswechsel – Vergleich der Angebote mit dem Bestand

Stand: 07.12.2026. Ausgewertet: neun Exporte des Browser-Agenten (Claude in Chrome, Liste und Kürzel E0–E8 in
Abschnitt 6), sein Auftrag (Handover vom 05.12.2026 mit Rechnungen A/B), die Akten unter `akten/versicherung/` und
[generali_offene_fragen.md](generali_offene_fragen.md). Belege im Archiv: Dokument-Id (erste 8 Stellen). Alle Beiträge
jährlich inkl. Versicherungsteuer. Summen und Prozente per Skript nachgerechnet. Keine Empfehlung: Beträge, Fristen und
die Entscheidungen, die du treffen musst.

## 1. Ergebnis

- **Mercedes DA-X 1818 (nur Haftpflicht):** 595,56 € (Generali-Antrag 2027) gegen ADAC Basis 368,39 € (SF 5) bzw. 385,13 € (SF 4) → **210,43–227,17 €/Jahr weniger (35–38 %)**. Welche SF-Klasse ein neuer Versicherer anerkennt, sagt erst die Antwort auf K3 (erbeten bis 18.12.2026).
- **Opel DA-V 200 (Haftpflicht + Vollkasko), nur Rechnung A:** 1.420,24 € (2026) gegen KRAVAG 1.179,90–1.306,32 € → **113,92–240,34 € weniger (8–17 %), aber ohne Rabattschutz und ohne Schutzbrief**, die der Generali-Vertrag hat. Rechnung B (SF 34/35) und der Preis mit Rabattschutz und Schutzbrief: **nicht ermittelt**.
- **Privathaftpflicht:** 101,98 € gegen Interrisk XL 59,98 € bzw. HUK24 Classic PLUS 65,50 € → **36,48–42,00 € weniger**.
- **Hausrat:** 194,96 € gegen DOCURA Cover 60,07 € bzw. HUK24 Basis 74,96 € → **120,00–134,89 € weniger**.
- **Summe der vier gerechneten Sparten:** heute 2.312,74 €; Ersparnis **480,83–644,40 €/Jahr** (21–28 %). Die Obergrenze enthält beim Opel weder Rabattschutz noch Schutzbrief; eine ADAC-Mitgliedschaft als Schutzbrief-Ersatz kostet 208–258 €/Jahr (E5). Anhänger, Glas, Unfall, Wohngebäude: nicht verglichen.
- **Als Nächstes:** Mercedes bis **26.12.2026** (Sonderkündigung, Eingang) entscheiden – nach der Antwort auf K2/K3 (erbeten bis 18.12.2026). Opel neu rechnen lassen (mit Rabattschutz und Schutzbrief, SF 15/15 und 34/35), sobald O1–O3 beantwortet sind; ordentlicher Kfz-Wechsel zum 01.01.2028 (Eingang bis 30.11.2027). Privathaftpflicht/Hausrat: Wechsel zum 01.12.2027 (Eingang bis 31.08.2027, Frist nicht belegt).

## 2. Spartabelle

„Heute“ = letzter belegter Beitrag bzw. der vereinbarte Vergleichswert. „Bestes vergleichbares Angebot“ = günstigster
Tarif, der die Vorgabe aus dem Handover erfüllt (Abweichungen in Spalte „Deckung“).

| Sparte | heute (Anbieter, €/Jahr, Beleg) | bestes vergleichbares Angebot (Anbieter, Tarif, €/Jahr, Quelle) | Ersparnis | Unterschiede in der Deckung | Annahmen / Unsicherheit |
|---|---|---|---|---|---|
| Mercedes, Rechnung A (SF 5) | Generali, Haftpflicht Optimal, **595,56** (Antrag 2027, e633972e; nicht unterschrieben) | ADAC Autoversicherung Basis, **368,39** (Check24, E8 §1, seit E0) | **227,17 € / 38,1 %** | beide 100 Mio. € pauschal; ADAC Note 1,1. Mit ADAC-Mitgliedschaft 349,97 | SF 5 nur laut Generali-Rechnung 2027 (750d9d41), mit Sondereinstufung; übertragbare SF offen (K3). 595,56 enthält drei 10-%-Boni, die an Wohngebäude und Bündel hängen (e633972e) |
| Mercedes, Rechnung B (SF 4) | wie oben, **595,56** | ADAC Basis, **385,13** (Check24, E8 §1, seit E0) | **210,43 € / 35,3 %** | wie oben; mit Mitgliedschaft 365,88 | SF 4 laut Antrag 2027; liegt die übertragbare SF darunter, sind alle Preise höher – nicht ermittelt |
| Opel, Rechnung A (Export: SF HP 15 / VK 16) | Generali, HP 537,33 + Kasko 882,91 = **1.420,24** (2026, a40b7562); Rechnung 2027 fehlt (U3) | KRAVAG KfzPolice-Kompakt, **1.179,90** (Check24, E8 §3b, seit E3) | **240,34 € / 16,9 %** | VK 300 / TK 150 €, freie Werkstatt wie Vorgabe; **ohne Rabattschutz, ohne Schutzbrief** (Generali: beides); Rückstufung laut Check24 „hart“ | VK-SF 16 statt Vorgabe 15; 16.000 km; Schaden 06/2024 als reguliert angegeben; Typklasse über Modellauswahl (Abschnitt 3.2) |
| Opel, Rechnung A, besser bewerteter Tarif | wie oben | KRAVAG KfzPolice-Exklusiv, **1.306,32** (Check24, E8 §3b, seit E3) | **113,92 € / 8,0 %** | wie Kompakt, Rückstufung „fair“, max. Deckung, Note 1,3; ohne Rabattschutz/Schutzbrief | wie oben |
| Opel, Rechnung B (SF 34/35) | wie oben | **nicht ermittelt** | – | – | der Browser-Agent hat nur eine SF-Variante gerechnet |
| Opel mit Rabattschutz + Schutzbrief | wie oben | **nicht ermittelt** (E8 §4 „noch offen“) | – | – | erst damit gleiche Leistung wie heute |
| Anhänger DA-Q 1233 | Generali, Haftpflicht, **54,55** (2026, c8387c28) | **nicht ermittelt** (nicht im Auftrag) | – | – | – |
| Privathaftpflicht (Familie) | Generali, Baustein im Bündel 560-PK-010117344306, **101,98** (2025/26, be5786c1; Rechnung 2026/27 fehlt) | Interrisk XL, **59,98** (Check24, E8 §3c, seit E4) | **42,00 € / 41,2 %** | 50 Mio. €, PV-Einspeisung eingeschlossen, keine kWp-Grenze genannt; Note 1,5. Generali-Deckungssumme unbekannt (U6) | kWp-Grenze und Flüssiggastank (2.700 l) bei Interrisk nicht geprüft; Alternative HUK24 Classic PLUS 65,50 (PV laut Bedingungen ja, E6) |
| Hausrat (180 m²) | Generali, Baustein im Bündel, **194,96** (be5786c1) | DOCURA Cover, **60,07** (Check24, E8 §3d, seit E4) | **134,89 € / 69,2 %** | 117.000 € Summe, grobe Fahrlässigkeit voll, Note 1,3; ohne Elementar/Glas/Fahrrad wie heute. Generali: Summe unbekannt, enthält „Schutzbriefleistungen“ (be5786c1) | Unterversicherungsverzicht bei Check24 nicht vermerkt; Alternative HUK24 Basis 74,96 (126.000 €, mit Verzicht, nur Massivbau, E8) |
| Glas | Generali, **82,66** (be5786c1) | **nicht ermittelt** (Vorgabe „ohne Glas“) | – | entfällt, wenn nicht neu abgeschlossen | deine Entscheidung |
| Unfall | Generali, **122,33** (be5786c1) | **nicht ermittelt** (zurückgestellt, Schein fehlt, U6) | – | – | Grundsumme, Progression, Rente unbekannt |
| Wohngebäude (nur Feuer) | Generali 560-PK-010062101346, **424,98** (2026/27, 7e9b5cd4) | **nicht ermittelt** (zurückgestellt) | – | – | Wohnfläche 120/160/180 m² und Bauart offen (W1, W2) |

Summen (Skript): heute Mercedes + Opel + PHV + Hausrat = 2.312,74 €. Günstigste vorgabegerechte Angebote (ADAC Basis SF 5,
KRAVAG Kompakt, Interrisk XL, DOCURA Cover) = 1.668,34 €, Ersparnis 644,40 €; mit ADAC Basis SF 4 627,66 €; mit
den jeweils besser bewerteten bzw. HUK-Tarifen (ADAC SF 4, KRAVAG Exklusiv, HUK24 Classic PLUS, HUK24 Basis) 480,83 €.
Ohne Opel (dort fehlt die gleiche Leistung): 387,32–404,06 €.

## 3. Je Sparte

### 3.1 Mercedes A 150, DA-X 1818 – nur Haftpflicht

Heute: Antrag Tarifumstellung 2027 (e633972e): Haftpflicht Optimal, 100 Mio. € pauschal, SF 4 / 50 %, R6, TK 16, 6.000 km,
Fahrer „Sonstige“ ab 23, ohne Rabattschutz, **595,56 €** mit Kunden-, Unfall- und VSP-Bonus je 10 % (Unfallbonus an
Vertrag 10117344306 = Bündel, VSP-Bonus an 10062101346 = Wohngebäude). Beitrag 2026 nach Korrektur 1.005,94 €
(7aea7d61, 1dfc5805); Rechnung 2027 über 2.023,95 € laut Generali überholt (750d9d41, 1dfc5805).

| Tarif (Quelle) | SF 5 | SF 4 | Merkmale laut Export |
|---|---|---|---|
| ADAC Basis, Mitglieder (Check24, E8 §1) | 349,97 | 365,88 | nur mit ADAC-Mitgliedschaft (5 % Rabatt, E0); max. Deckung, Note 1,1 |
| **ADAC Basis** (Check24, E8 §1) | **368,39** | **385,13** | günstigster ohne Mitgliedschaft, der 100 Mio. € erfüllt; Note 1,1, Bewertung 4,2 |
| BavariaDirekt Komfort S online (E8 §1) | 365,01 | 381,16 | eingeschränkte Deckungssummen – erfüllt die Vorgabe nicht |
| BavariaDirekt Komfort M / L online (E8 §1; L nur E0) | 372,46 / 373,07 | 388,94 / 389,58 | Note 1,5 / 1,4 |
| HUK24 Basis / Classic (HUK24, E8 §1) | 422,26 / 452,08 | 450,64 / 482,60 | 100 Mio. €; Basis stärkere Rückstufung, ohne Mallorca-Police |
| Verti Premium **Teilkasko**, SB 150 €, freie Werkstatt (E8 §2) | 366,00 | 375,20 | mehr Deckung als Vorgabe (Diebstahl, Glas, Wild, Sturm, Brand), Note 1,1 |
| ADAC Teilkasko, Mitglieder (E8 §3e) | 407,90 | – | freie Werkstatt außer Glas |

Ersparnis gegen 595,56 € (Skript): ADAC Basis 227,17 € (SF 5) / 210,43 € (SF 4); ADAC Mitglieder 245,59 / 229,68 €
(ohne Mitgliedsbeitrag); Verti Premium TK 229,56 / 220,36 €; HUK24 Basis 173,30 / 144,92 €.

- **Abweichung zum heutigen Vertrag:** Fahrerkreis neu ohne Altersgrenze (alle vier Fahrer, 32–62 Jahre); heute „ab 23 bis
  unter 60“ (Akte generali_kfz). Werkstattbindung spielt bei reiner Haftpflicht keine Rolle. Teilkasko stand nicht in deiner
  Vorgabe („nur Haftpflicht“, K1); Verti Premium TK kostet weniger als ADAC Basis ohne Mitgliedschaft (E0, E8 §2).
- **Eingaben des Browser-Agenten:** SF 5 / SF 4 wie Handover; 6.000 km; Privatgrund nicht abschließbar; Schaden 2022 außerhalb
  „regulierte Schäden letzte 3 Jahre“; weiteres Auto Opel „auf mich, SF 15“; Kombi-Rabatte PHV, Hausrat, Glas, Unfall, Rente
  „bei Sonstige“; Eltern als sonstige Fahrer im eigenen Haushalt; HUK24 „Ingenieur: nein“, weitere Fahrer nur pauschal (E0).
- **Ungeprüft / fraglich:** (1) Die übertragbare SF ohne Sondereinstufung ist offen (K3); sie kann unter SF 4 liegen – dann
  gilt keine der beiden Rechnungen. (2) „Opel auf mich, SF 15“: Versicherungsnehmer des Opels ist die Firma, und SF 15 ist eine
  Annahme, keine Bestätigung der Generali. (3) HUK24 fragte weder Vorversicherer noch Vorschäden; der Preis kann sich bei der
  Prüfung ändern. (4) HUK24 „Ingenieur“: dein Abschluss ist nicht belegt; bei „ja“ gäbe es einen Berufsrabatt (E0). (5) Eigener
  Haushalt der Eltern: im Handover als Tatsache, in den Belegen nur abgeleitet (Angabenliste zum Handover). (6) Verti-Cashback
  30 € galt bis 06.12.2026 – abgelaufen.
- **Bleibst du beim Mercedes bei der Generali und wechselst die übrigen Verträge, entfallen die Boni.** Ohne sie läge der Beitrag
  bei rund 817–851 € (eigene Schätzung: 595,56 / 0,9³ bzw. / 0,7; wie die Generali die Boni verrechnet, ist nicht belegt).

### 3.2 Opel Zafira Life, DA-V 200 – Haftpflicht und Vollkasko

Heute (a40b7562, 2026): VN Firma Staudengärtnerei, Haftpflicht Optimal 100 Mio. € **mit Rabattschutz** 537,33 € +
Vollkasko Optimal SB 300 € / TK 150 € **mit Schutzbrief (Kasko Plus) und Rabattschutz** 882,91 € = **1.420,24 €**;
schadenfreie Jahre 33 / 34, R6/R3, TK 19/24, bis 15.000 km, Fahrer ab 23. Eine Werkstattbindung nennen weder Schein
(d17d11c4) noch Rechnung. Sondereinstufung und Rabattschutz: beim Wechsel wird nur die schadenfreie Zeit ohne beides
bestätigt (a40b7562, d17d11c4). Rechnung 2027 nicht im Archiv.

Bestes nach Vorgabe (VK 300 / TK 150, freie Werkstatt, **ohne** Schutzbrief und Rabattschutz; Check24, E8 §3b, seit E3):

| Tarif | €/Jahr | Ersparnis | Rückstufung | Merkmale |
|---|---|---|---|---|
| KRAVAG KfzPolice-Kompakt Glas | 1.078,81 | 341,43 € / 24,0 % | hart | Werkstattbindung bei Glasbruch; einmalig 60 € Cashback |
| **KRAVAG KfzPolice-Kompakt** | **1.179,90** | **240,34 € / 16,9 %** | hart | voll freie Werkstatt; Note 1,7 |
| KRAVAG KfzPolice-Exklusiv Glas | 1.260,82 | 159,42 € / 11,2 % | fair | max. Deckung, Werkstattbindung bei Glas; Note 1,3 |
| **KRAVAG KfzPolice-Exklusiv** | **1.306,32** | **113,92 € / 8,0 %** | fair | voll freie Werkstatt; Note 1,3 |
| KRAVAG Exklusiv Kasko Spezial | 1.541,16 | teurer | fair | 25 Monate Kaufpreisentschädigung |
| AdmiralDirekt Basis / Komfort | 1.603,85 / 1.617,86 | teurer | fair | – |

Weitere Listen (nicht vergleichbar, nur zur Einordnung): mit Werkstattbindung, VK 500 / TK 150 € (E8 §3a, seit E2):
KRAVAG Kompakt 1.047,87 €, Exklusiv 1.160,13 €, AdmiralDirekt 1.242,55–1.331,77 €. Mit Höchst-Selbstbeteiligung (E8 §3,
seit E1): KRAVAG Kompakt 776,06 €, ERGO 808,01–923,98 €. Nur Haftpflicht ab 360 €, Teilkasko ab 501 € (9 Tarife; viele
Versicherer nehmen „nur gewerblich“ über Check24 nicht). HUK24 und ADAC für den Opel: **nicht ermittelt** (ADAC nimmt laut
E5 nur natürliche Personen als Mitglied; Firmenfahrzeug direkt klären).

- **Abweichung zum heutigen Vertrag:** kein Rabattschutz (ein Schaden im Jahr ohne Rückstufung), kein Schutzbrief. KRAVAG Kompakt
  stuft laut Check24 nach einem Schaden stärker zurück als Exklusiv; die Generali-Rückstufungstabelle liegt nicht vor (E8 §3b).
- **Eingaben des Browser-Agenten (E8 §6):** SF Haftpflicht 15, **Vollkasko 16** („eine Klasse über HP“); 16.000 km; „nur gewerblich,
  Warenauslieferung (unentgeltlich) nur für eigene Zwecke“; VN „Selbstständige/r“, Branche Agrar; Fahrer wie Mercedes; Generali
  länger als 1 Jahr, nicht gekündigt; Haftpflichtschaden **Juni 2024** (Monat angenommen) als regulierter Schaden; Fahrzeug über
  Marke/Modell 3003/BAX.
- **Falsch oder ungeprüft gegenüber Handover und Akten:**
  1. **Rechnung B (SF 34/35) fehlt ganz.** Gerechnet ist nur eine Variante nahe Rechnung A.
  2. **VK-SF 16 statt 15** (Handover Rechnung A: 15 / 15). Der Preis liegt damit eher unter dem der Vorgabe.
  3. **Ohne Rabattschutz und Schutzbrief**, obwohl der Handover „mit Rabattschutz in beiden Rechnungen“ und „mit Schutzbrief“
     vorgab. Die Preise sind daher nicht die gleiche Leistung wie die 1.420,24 €.
  4. **SF 15 „bestätigt“** (E8 §5): bestätigt hat das nur die Rechnungsannahme, nicht die Generali. Was sie einem
     Nachversicherer bestätigt, fragen O1–O3 (seit 07.12.2026 gestellt, Mail ff4aec25).
  5. **16.000 km:** Vertrag 15.000 km (d17d11c4); seit 07.12.2026 belegt 59.857 km, hochgerechnet rund 14.340 km/Jahr
     ([generali_offene_fragen.md](generali_offene_fragen.md), „Nicht fragen“). Die Preise rechnen mit mehr km als nötig.
  6. **Nutzung „Warenauslieferung“** gegenüber Vertrag „Eigenverwendung, Pkw ohne Vermietung“ (bbfd1b60, d17d11c4); ob die
     Rechnerkategorie passt, ist nicht geprüft.
  7. **Typklasse:** TSN „0BAX“ wurde abgelehnt, gewählt über Modell mit Hinweis Baujahr 2019–2022 gegen EZ 03/2023; die
     Generali rechnet TK 19/24.
  8. **Schaden 2024:** dass es ein Haftpflichtschaden mit dem Ford war, ist nur abgeleitet (O2 offen), der Monat angenommen.
     Ob der Rechner SF 15 und diesen Schaden doppelt wertet, ist nicht belegt.
  9. **Versicherungsnehmer:** Check24 mit dir als „Selbstständige/r“ (E8 §6), E8 §3e nennt „VN Firma“; heute ist VN die Firma.
- **Zeitpunkt:** gerechnet mit Beginn 01.01.2027. Ein Wechsel ist ordentlich erst zum 01.01.2028 möglich, früher nur bei einer
  Beitragserhöhung in der Rechnung 2027 (Frist siehe Abschnitt 5). Preise für 2028: nicht ermittelt.

### 3.3 Anhänger DA-Q 1233

Heute 54,55 € (2026, c8387c28), Haftpflicht 100 Mio. €. Nicht Teil des Auftrags („wandert mit dem Opel“). Vergleichsangebot:
nicht ermittelt.

### 3.4 Privathaftpflicht

Heute: Baustein im Generali-Bündel 560-PK-010117344306, **101,98 €** (2025/26, inkl. 10 % Angleichungszuschlag, be5786c1),
gilt für die Familie. Deckungssumme und Bedingungen unbekannt (Versicherungsschein fehlt, U6); ob die PV-Anlage gedeckt ist,
fragt W3 b). Die Ehefrau hat zusätzlich eine eigene HUK-Single-Haftpflicht, 56,94 €/Jahr (7c7e6328, Akte
huk_privathaftpflicht_ehefrau) – kündigen kann nur sie.

Filter Check24 (E8 §3c, seit E4): Familie mit 1 Kind, mind. 50 Mio. €, ohne SB, selbst genutztes Einfamilienhaus, Beginn
01.12.2027; 91 Tarife ab 58 €; PV 10,2 kWp mit Einspeisung in den Tarifdetails geprüft.

| Tarif (Quelle) | €/Jahr | Ersparnis | PV-Anlage | Merkmale |
|---|---|---|---|---|
| WGV Komfort M (E8 §3c) | 58,51 | – | nur bis 10 kWp – 10,2 kWp **nicht** gedeckt | erfüllt die Vorgabe nicht |
| **Interrisk XL** (E8 §3c) | **59,98** | **42,00 € / 41,2 %** | inkl. Einspeisung, keine kWp-Grenze genannt | 50 Mio. €, Note 1,5 |
| HUK24 Classic PLUS (HUK24, E8, seit E6) | 65,50 | 36,48 € / 35,8 % | ja (Bedingungen A 1.8.2, Stand 2020/2022; kWp-Grenze nicht geprüft) | 100 Mio. €, Forderungsausfall 50 Mio. €, Flüssiggastank bis 10.000 l |
| CarePlus Top (E8 §3c) | 68,09 | 33,89 € | inkl. Einspeisung | 50 Mio. € |
| Interrisk XXL (E8 §3c) | 71,40 | 30,58 € | inkl. Einspeisung | 50 Mio. € |
| Allianz Direct DIRECT Plus (E8 §3c) | 71,66 (66,66 nach Cashback) | 30,32 € | Einspeisung nicht ausdrücklich genannt | Note 1,3, Ausfalldeckung |

Nicht vorgabegerecht: HUK24 Basis 48,85 € (10 Mio. €, keine PV), HUK24 Classic 57,50 € (keine PV), NV PrivatSpar 66,64 € (keine
PV). ADAC: mit 50 Mio. € und Eigenheim nicht in der Check24-Liste; direkt nicht gerechnet (E5).

- **Ungeprüft:** kWp-Grenze bei Interrisk; Flüssiggastank (2.700 l) fragt Check24 nicht ab – Deckung bei Interrisk nicht geprüft
  (bei HUK24 Classic/PLUS laut Bedingungen bis 10.000 l); HUK-Bedingungen von 2020/2022. HUK24-Aktion: 25 % (max. 15 €) im
  ersten Jahr, nur bis 13.12.2026 (E6) – nicht in den Ersparnissen enthalten.

### 3.5 Hausrat

Heute: Baustein im Bündel, **194,96 €** (be5786c1): Feuer, Einbruchdiebstahl/Raub/Vandalismus, Leitungswasser, Sturm/Hagel,
180 m², Anpassungsfaktor 1,23, dazu „Schutzbriefleistungen gemäß Versicherungsschein“; Versicherungssumme, Selbstbeteiligung,
grobe Fahrlässigkeit: unbekannt (U6).

Check24 (E8 §3d, seit E4): 180 m², Summe 117.000 € (650 €/m²), ohne SB, ohne Fahrrad, Glas, Elementar, 148 Tarife.
HUK24 (E8, neu in E8): Summe 126.000 € (700 €/m²) mit Unterversicherungsverzicht, sonst gleich.

| Tarif (Quelle) | €/Jahr | Ersparnis | grobe Fahrlässigkeit | Merkmale |
|---|---|---|---|---|
| Sachpool Exklusiv (E8 §3d) | 57,08 | 137,88 € | 117.000 € | Allgefahrendeckung, Note 1,8; Bedingung 5 Jahre ohne Vorschaden |
| **DOCURA Cover** (E8 §3d) | **60,07** | **134,89 € / 69,2 %** | 117.000 € | Note 1,3; Wertsachen 46.800 € |
| Allianz Direct DIRECT (E8 §3d) | 71,57 | 123,39 € | 117.000 € | Note 1,2 |
| HUK24 Basis (E8) | 74,96 | 120,00 € / 61,6 % | voll | Summe 126.000 €; nur Massiv-/Fertighaus mit hartem Dach |
| agencio natura optimum (E8 §3d) | 87,79 | 107,17 € | 117.000 € | Note 1,0 |
| HUK24 Classic (E8) | 88,19 | 106,77 € | voll | + Seng-/Schmorschäden, Rauch/Ruß, Diebstahl aus Kfz |

Billigere Tarife (agencio natura base 42,60 €, MVK 54,36 €: grobe Fahrlässigkeit 0 €; Syncro24 52,10 €: 5.000 €; AXA 44,85 €:
ohne Angabe) schließen grobe Fahrlässigkeit ganz oder teilweise aus bzw. nennen sie nicht (E8 §3d). ADAC Hausrat: nicht bei
Check24, direkt nicht gerechnet (E5).

- **Ungeprüft:** Ob Check24 mit Unterversicherungsverzicht gerechnet hat, steht im Export nicht (Handover verlangte ihn).
  Check24 und HUK24 rechnen mit verschiedenen Summen – die Preise beider Seiten sind nicht auf gleicher Basis. Wohnfläche:
  180 m² hast du bestätigt (E0); KfW nennt 160 m² (d620f4d4). Bauart offen: auf der Wohngebäude-Rechnung 2024 steht
  handschriftlich „Fachwerkhaus“ und „Aufstockung in Holzbauweise“ (526ad354), für welches Haus, ist nicht belegt; HUK24 gilt
  nur für Massiv-/Fertighaus. Schutzbriefleistungen des Generali-Hausrats: in den Angeboten nicht verglichen.
- **Bündel:** Interrisk XL + DOCURA Cover = 120,05 € statt 296,94 € (Generali PHV + Hausrat), HUK24 Classic PLUS + Basis =
  140,46 € (E8). Das Generali-Bündel kostet mit Glas 82,66 € und Unfall 122,33 € insgesamt 501,93 € (be5786c1). Ob einzelne
  Sparten des Bündels getrennt kündbar sind, steht in keinem Papier (AVB fehlen).

### 3.6 ADAC-Mitgliedschaft statt Schutzbrief (E5)

Preise 2026 laut ADAC-Seite, Erhöhung im 1. Halbjahr 2027 beschlossen (Beträge offen): euer Haushalt Plus 129 €, Eltern
(eigener Haushalt) Plus 129 € oder Basis 79 € → **208–258 €/Jahr**. Pannenhilfe ist personenbezogen (gilt in jedem Auto, das
das Mitglied fährt, auch im Opel); die Eltern können nicht in eure Familienmitgliedschaft. Mitgliederrabatte: Kfz bis 15 %,
Hausrat und Haftpflicht je 10 %; beim Mercedes macht das rund 18 €/Jahr aus (E5) – die Mitgliedschaft trägt sich laut Export
nicht über Rabatte.

## 4. Was fehlt für eine belastbare Entscheidung

| Angabe | wofür | woher |
|---|---|---|
| Übertragbare SF und regulierte Schäden Mercedes, ohne Sondereinstufung | ob Rechnung A, B oder eine schlechtere SF gilt | Generali, Frage K3 (Mail 2, erbeten bis 18.12.2026) |
| Laufzeit des Sonderkündigungsrechts Mercedes | Frist 26.12.2026 oder später | Generali, K2; neue Rechnung 2027 (U2) |
| Übertragbare SF Haftpflicht/Vollkasko Opel ohne Sondereinstufung und Rabattschutz; Schaden 2024 Ford; Erklärung der Bezugsperson (Vater) | Wahl zwischen Rechnung A und B; ob der Rabatt überhaupt übertragbar ist | Generali, O1–O3 (Mail 2, seit 07.12.2026) |
| Opel neu gerechnet: SF 15/15 und 34/35, mit Rabattschutz und Schutzbrief (bzw. ohne Schutzbrief + ADAC), 15.000 km, korrekte TSN | gleiche Leistung wie 1.420,24 € | Vergleichsrechner (Check24, HUK24), nach O1–O3 |
| Opel- und Anhänger-Rechnung 2027 | heutiger Beitrag 2027; ob ein Sonderkündigungsrecht entsteht | Papierpost an die Firma, sonst U3/U4 |
| Vergleich Anhänger | Ersparnis Anhänger | Rechner, falls der Anhänger mitwechseln soll |
| Versicherungsschein Bündel: PHV-Deckungssumme, Hausrat-Summe, Schutzbriefleistungen, Unfall-Summen, Kündigungsfrist, Beitrag 2026/27 | gleiche Leistung bei PHV/Hausrat/Unfall; Frist 31.08.2027 | Generali, Mail 2 Punkt 11 (U6) |
| PV 10,2 kWp und Flüssiggastank bei Interrisk XL; aktuelle HUK-Bedingungen | ob der günstigste PHV-Tarif die Vorgabe wirklich erfüllt | Tarifbedingungen des Anbieters |
| Unterversicherungsverzicht DOCURA; Bauart des Hauses | ob der Hausrat-Preis gilt | Tarifdetails; deine Angabe |
| ADAC direkt (Mercedes, PHV, Hausrat); Mitgliedsbeiträge 2027 | Variante „alles beim ADAC“ | adac.de (ließ sich nicht öffnen, E0) |
| Wohnfläche/Bauart Wohngebäude, VGB | Vergleich Wohngebäude | W1, W2, U5 |
| Ob du Glas und Unfall weiter willst | ob 82,66 + 122,33 € entfallen oder neu zu vergleichen sind | deine Entscheidung |
| Ergebnisseiten als PDF | Beleg der Preise im Archiv | laut E8 §4 noch nicht in `inbox\` |

## 5. Fristen

Aus [generali_offene_fragen.md](generali_offene_fragen.md), Abschnitt „Was eilt“ (nicht neu ermittelt):

| Frist | Was | Vertrag |
|---|---|---|
| 18.12.2026 | Antworten zum Mercedes erbeten (K2–K4, Mail 2) | Mercedes DA-X 1818 |
| **26.12.2026** | Sonderkündigung wegen Beitragserhöhung muss eingegangen sein (750d9d41 S. 3) | Mercedes DA-X 1818 |
| ca. Ende 12/2026 | nur falls die Rechnungen 2027 erhöhen: je 1 Monat ab Zugang | Opel DA-V 200, Anhänger DA-Q 1233 |
| 18.01.2027 | Link zum Generali-Antrag 595,56 € läuft ab (e633972e) | Mercedes DA-X 1818 |
| 31.01.2027 | ordentliche Kündigung zum 01.05.2027, falls 3 Monate gelten [nicht belegt] | Wohngebäude |
| 31.08.2027 | Kündigung zum 01.12.2027, falls 3 Monate [nicht belegt] | Bündel 560-PK-010117344306 |
| 30.11.2027 | ordentliche Kündigung zum 01.01.2028 (Mercedes belegt 4ab71bfb; Opel, Anhänger allgemein) | alle Kfz |

Aus den Exporten: HUK24-Aktion 25 % (max. 15 €) im ersten Jahr bis 13.12.2026 (E6, E8); Verti-Cashback bis 06.12.2026
(abgelaufen).

**Was du entscheiden musst:** (1) Mercedes bis 26.12.2026: beim Generali-Antrag bleiben (595,56 €, Boni hängen an den
anderen Verträgen) oder zum 01.01.2027 wechseln – und ob nur Haftpflicht oder Teilkasko, mit oder ohne ADAC-Mitgliedschaft.
(2) Opel: welche Leistung der neue Vertrag haben soll (Rabattschutz, Schutzbrief oder ADAC, freie Werkstatt,
Selbstbeteiligung) – erst dann ist ein vergleichbarer Preis rechenbar; Wechsel zum 01.01.2028 oder bei Erhöhung früher.
(3) Privathaftpflicht und Hausrat zum 01.12.2027: welcher Tarif; ob Glas und Unfall bleiben. (4) ADAC-Mitgliedschaft für
beide Haushalte (208–258 €/Jahr) als Ersatz für den Schutzbrief.

## 6. Ausgewertete Exporte und Widersprüche

Dateien in `Downloads\` (nur gelesen), Zeit = Änderungszeit. Regel: dieselbe Angabe in mehreren Dateien → jüngste gilt;
was nur in einer älteren steht, bleibt gültig.

| Kürzel | Datei | Datum, Uhrzeit | neu oder korrigiert |
|---|---|---|---|
| E0 | `vergleich_ergebnisse.md` | 05.12.2026 23:11 | Mercedes Check24 und HUK24, Rechnungen A und B; Teilkasko-Zusatz; Fragen an dich; Annahmen. Nur hier: BavariaDirekt Komfort L 373,07/389,58 €, Verti Basis Kasko Clever 353,20 € (Werkstattbindung), ADAC-Mitgliederrabatt 5 %, HUK24 weitere Fahrer nur pauschal, Check24 51 HP-Tarife ab 349 € |
| E1 | `vergleich_ergebnisse (1).md` | 07.12.2026 08:52 | neu gegliedert, Kurzfazit; Opel erste Check24-Liste (ab 776,06 €, Standardfilter); Opel-Annahmen; Liste „noch offen“ |
| E2 | `vergleich_ergebnisse (2).md` | 07.12.2026 09:11 | §3a Opel mit Check24-Empfehlung (VK 500 / TK 150, Werkstattbindung); **Korrektur:** die 776,06-€-Liste galt mit 2.500 € SB |
| E3 | `vergleich_ergebnisse (3).md` | 07.12.2026 09:15 | §3b Opel nach Vorgabe (VK 300 / TK 150, freie Werkstatt, ohne Schutzbrief/Rabattschutz); Rückstufung |
| E4 | `vergleich_ergebnisse (4).md` | 07.12.2026 09:25 | §3c Privathaftpflicht und §3d Hausrat (Check24); Bündelsumme; „noch offen“ ergänzt (Opel mit Rabattschutz, Wohngebäude) |
| E5 | `vergleich_ergebnisse (5).md` | 07.12.2026 10:16 | §3e ADAC-Variante: Mitgliedschaft, ADAC-Tarife soweit gerechnet |
| E6 | `vergleich_ergebnisse (6).md` | 07.12.2026 10:29 | HUK24 Privathaftpflicht mit PV-Prüfung |
| E7 | `vergleich_ergebnisse (7).md` | 07.12.2026 10:30 | inhaltsgleich mit E6 |
| E8 | `vergleich_ergebnisse (8).md` | 07.12.2026 10:39 | HUK24 Hausrat; Bündelzeile um HUK24 ergänzt |

Zahlen, die in mehreren Dateien stehen (Mercedes, Teilkasko), sind in allen Dateien gleich; keine Preiskorrektur zwischen den
Exporten.

**Aufgelöst:**
- Kurzfazit in E1–E8 nennt den Opel „ab 776,06 €“ und Privathaftpflicht/Hausrat „noch nicht gerechnet“: von den später
  angefügten Abschnitten §3a–§3e derselben Dateien überholt.
- Selbstbeteiligung der 776,06-€-Liste: §3 (seit E1) „SB VK/TK 1.000 €“, §3a (seit E2) „2.500 € SB“. Die jüngere Angabe gilt
  (2.500 €); für den Vergleich ohne Belang, die Liste erfüllt die Vorgabe ohnehin nicht. Der alte Text steht in E8 aber
  unverändert.
- Rechnungen A/B Mercedes (E0 Tabelle, E1–E8 §1): gleiche Beträge.

**Offen:**
- Opel-SF: E8 §5 „SF 15 (bestätigt)“ gegen Handover (Rechnung A = vorsichtige Annahme, B = SF 34/35) und Stand der Akten
  (O1–O3 unbeantwortet). Eine Bestätigung der Generali gibt es nicht.
- Opel-Vollkasko-SF: Export SF 16, Handover SF 15.
- Opel-Rabattschutz: Handover „mit Rabattschutz in beiden Rechnungen“, E8 §3 und §4 „mit und ohne Rabattschutz“; gerechnet nur
  ohne.
- Opel-Versicherungsnehmer: E8 §6 „Selbstständige/r“, E8 §3e „VN Firma“.
- Hausrat-Summe: Check24 117.000 €, HUK24 126.000 € – unterschiedliche Grundlage, die Preise sind nicht direkt vergleichbar.
