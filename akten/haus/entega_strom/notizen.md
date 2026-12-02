# Strom ENTEGA Ökostrom eco, Vertragskonto 2004092484 (Groß-Umstädter Str. 20)

Stand: 02.12.2026. Grundlage: die Archivdokumente dieser Akte (Ids = erste 8 Stellen), dazu die Bankbuchungen
des Girokontos (Bank-Ids, Lastschriften „ENTEGA Plus“, Gläubiger-ID DE29ZZZ00000219734) und der Entega-Check vom
02.12.2026 (außerhalb des Repos). Stammdaten, Abschläge und Termine maschinenlesbar in [akte.toml](akte.toml).

## Vertrag

- ENTEGA Plus GmbH, Darmstadt; Vertragskonto **2004092484**, Verbrauchsstelle Groß-Umstädter Str. 20, Vertragspartner Gunnar.
- Tarif **ENTEGA Ökostrom eco**, Sparte Strom, Lieferbeginn **01.09.2023**, Mindestlaufzeit 12 Monate, Preisgarantie
  12 Monate ab Lieferbeginn (Ausnahmen: Steuern, Umlagen, staatlich veranlasste Mehrbelastungen) – beides endete am
  31.08.2024 (8782a43f vom 01.09.2023, 1df22d73 vom 08.09.2023).
- Zwei Zähler unter diesem Vertragskonto: **1EMH0007220966** (Marktlokation 51186721060) und **1ISK0083695315**
  (Marktlokation 51186721200). Die erste Bestätigung (8782a43f) nennt nur den ersten, die zweite (1df22d73) beide.
- Preise 2023 je Zähler: Arbeitspreis 26,47 ct/kWh brutto, Grundpreis 176,76 €/Jahr brutto. Neukundenprämie
  „gemäß Auftragsbestätigung“, laut Bestätigung auf der ersten Jahresrechnung gutzuschreiben.
- Zahlung: monatlicher Abschlag per SEPA-Lastschrift, Mandat 101200001978965 (1df22d73). Die Bankverbindung wurde
  am 07.09.2023 auf die Sparkasse geändert, Abbuchung von dort ab 11.09.2023 (ac074240).
- Messstellenbetreiber ist die e-netz Südhessen AG (Entega-Konzern): Aufforderungen zur Zählerstandsmeldung bis
  27.03.2024 für beide Zähler (f48fc682, a070a540). Ob gemeldet wurde, steht nirgends.

## Abschläge und Kosten

| ab | Abschlag/Monat | Beleg |
|---|---|---|
| 21.09.2023 | 70,00 € (1 Zähler) | 8782a43f, Plan in ac074240 |
| 23.10.2023 | 140,00 € (2 × 70) | 1df22d73; die 6 Buchungen bis 21.02.2024 stimmen auf den Cent |
| 22.04.2024 | 179,00 € | nur Bank |
| 22.04.2025 | 150,00 € | nur Bank |
| 21.04.2026 | **305,00 €** | nur Bank, letzte Abbuchung 23.11.2026 |

Jahresrechnungen, nur aus den Bankbuchungen rekonstruiert (Verbrauch, Zeitraum, Zählerstände unbekannt):

| Rechnung vom | Buchung | Ergebnis | Abschläge davor | Kosten des Zeitraums |
|---|---|---|---|---|
| 28.03.2024 | 15.04.2024 (Bank-Id 70) | Nachzahlung 434,55 € | 770,00 € | 1.204,55 € (ca. 09/2023–03/2024) |
| 07.04.2025 | 14.04.2025 (Bank-Id 764) | Guthaben 194,58 € | 1.969,00 € | 1.774,42 € |
| 08.04.2026 | 24.04.2026 (Bank-Id 1497) | Nachzahlung 1.672,03 € | 1.650,00 € | **3.322,03 €** |

Abbuchungen je Kalenderjahr (netto): 2023 490,00 €, 2024 2.325,55 €, 2025 1.513,42 €, 2026 bis 23.11. 4.412,03 €.
Keine Rücklastschrift, keine Mahnung, keine doppelte Abbuchung. Im März 2024, 2025 und 2026 fehlt je ein Abschlag
(jeweils Rechnung im April), nur durch die Bank belegt.

**Kosten 2025/26 fast verdoppelt** (+1.547,61 € gegenüber dem Vorjahr, Abschlag 305 € = 3.660 €/Jahr). Zeitlich
fällt das mit der Wärmepumpe (Schlussrechnung 86f49446 vom 14.02.2025) und dem Ende der Preisgarantie (31.08.2024)
zusammen. Ob Verbrauch oder Preis die Ursache ist, lässt sich ohne die Rechnung vom 08.04.2026 nicht sagen.

## Nicht belegt

- Kein Schreiben zu Tarif und Preisen nach Ende der Preisgarantie: welcher Tarif seit 09/2024 gilt, seine Preise,
  Verlängerung, Kündigungsfrist und ein etwaiges Sonderkündigungsrecht bei Preisänderung stehen in keinem Papier,
  auch nicht in den Mails.
- Kein Schreiben zu den Abschlägen 179, 150 und 305 €.
- PV-Anlage (10,2 kWp, in Betrieb seit 09.09.2024, Einspeisung über e-netz, eigenes Vertragskonto): an diesem
  Vertrag ist dazu nichts dokumentiert; Bezugs-/Eigenverbrauchs-Zählerkonstellation unklar.
- **Wärmepumpen-Zähler:** Gunnar hat dem Elektriker (TW Elektrotechnik) am 03.11.2026 für die „Anmeldung beim EVU“
  die Zählernummer 1 DZG00 6234 1837 genannt (6021ac7c). Dieselbe Nummer **1DZG0062341837** führt die e-netz-Abrechnung
  der Einspeisevergütung 2025 vom 17.02.2026 (162942ae) als Zähler der Messung „Einspeisung Netz“ (Marktlokation
  51190872065). Weder in den Entega-Bestätigungen noch in den Zählerstands-Aufforderungen 2024 kommt diese Nummer vor.
  Ob die Wärmepumpe über diesen Zähler, über einen der beiden Entega-Zähler oder über einen eigenen Zähler läuft
  und unter welchem Vertrag ihr Strom abgerechnet wird, ist nicht belegt.
- Ummeldung 2023: Am 28.08.2023 ging das Formular Ab-/Ummeldung (Vorgang 5811177) für vier ältere Vertragskonten an
  Entega (bd4eed35, 2424d4a9), darunter 2002034848 und 2002034855 an der Str. 20 (vermutlich die Vorgänger der beiden
  Zähler, nicht belegt). Eine Antwort oder Schlussrechnung dieser Altverträge liegt nicht vor.
- Zählerstände: Foto der beiden Zähler (a1cea3cd, Ablesedatum unbekannt: 1ISK 5752 kWh, 1EMH 25241 kWh) und eine
  handschriftliche Notiz ohne Datum (c90ae8a5: 1EMH 25134 kWh, 1ISK 5374 kWh). Kein Abgleich mit Abrechnungsständen
  möglich.

## Was fehlt (vermutlich im Kundenportal meineentega.de oder in der Papierpost)

- [ ] Jahresrechnungen vom **28.03.2024**, **07.04.2025** und **08.04.2026** (Verbrauch, Zeitraum, Zählerstände,
      Preise, Neukundenprämie).
- [ ] Auftragsbestätigung und Vertragsbedingungen zum Tarif Ökostrom eco (Verlängerung, Kündigungsfrist, Prämie).
- [ ] Schreiben zu den Abschlagsänderungen (179, 150, 305 €) und zu Preisänderungen/Tarif nach 08/2024.
- [ ] Antwort von Entega zur Ummeldung vom 28.08.2023 und Schlussrechnungen der Altverträge an der Str. 20.
- [ ] Anmeldung/Bestätigung des Wärmepumpen-Stromzählers beim Versorger, Zuordnung Zähler ↔ Vertrag.
- [ ] Rückmeldung der Zählerstände 2024.

## Termine

- 21.12.2026: nächste Abschlagsabbuchung 305 € erwartet (Bankmuster).
- 28.02.2027: Zählerstand der PV-Einspeisung zum 31.12. an e-netz melden (09e605fe; betrifft die Einspeisung, nicht
  diesen Vertrag; Ablesekarte kommt meist im Dezember).
- März/April 2027: nächste Jahresrechnung erwartet (Muster 2024–2026).
- Kündigungstermin: nicht ermittelbar (kein Vertragstext).

## Offene Entscheidungen (Gunnars)

- Rechnung vom 08.04.2026 beschaffen und klären, ob Verbrauch (Wärmepumpe) oder Preis die Kosten verdoppelt hat;
  danach entscheiden, ob Abschlag, Tarif oder Anbieter angepasst werden sollen.
- Bei Entega erfragen, welcher Tarif und welche Kündigungsfrist seit 09/2024 gelten.
- Klären, welcher Zähler die Wärmepumpe misst und ob die dem Elektriker genannte Nummer (1 DZG00 6234 1837, laut
  e-netz der Einspeisezähler) die richtige war.
- Klären, wer Vertragspartner und Zahler der übrigen 2023 umgemeldeten Vertragskonten ist.

## Dokumente dieser Akte

8782a43f (Vertragsbestätigung 01.09.2023), ac074240 (Bankverbindung/Abschlagsplan 07.09.2023), 1df22d73
(Vertragsbestätigung zwei Zähler 08.09.2023), f48fc682 und a070a540 (e-netz, Zählerstandsmeldung 2024 je Zähler).
Bewusst nicht zugeordnet: bd4eed35/2424d4a9 (Ummeldung anderer Vertragskonten), a1cea3cd und c90ae8a5 (Zählerstände,
c90ae8a5 auch fremde Zähler), 6021ac7c (Wärmepumpen-Zähler), 4423da3b, 6535d62d, 0f59e2b1 (andere Zähler), die
PV-/Einspeise-Papiere der e-netz.
