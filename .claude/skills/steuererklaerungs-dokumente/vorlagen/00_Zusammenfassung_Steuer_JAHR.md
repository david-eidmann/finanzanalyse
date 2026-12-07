# Einkommensteuer {JAHR} – Zusammenfassung und Nachweise

Stand {STAND}. Für David und den Steuerberater (Musterkanzlei, die schon die Erklärung {VORJAHR} gemacht hat).
**Keine Steuerberatung:** Hier stehen Fakten, Beträge und Belege. Ob und wie ein Posten angesetzt wird, entscheidet der Steuerberater.

**Aufbau:** Je Abschnitt eine Tabelle Posten – Betrag {JAHR} – Nachweis – Status. Nachweise liegen in `Nachweise\<Abschnitt>\` als
Kopie des Originals aus dem Archiv; die 8 Zeichen vor der Endung sind die Archiv-Kennung. Zahlungen, die nur als Bankbuchung
belegt sind, stehen in `Nachweise\Zahlungen_{JAHR}.md` (nach denselben Abschnittsnummern).
Status: **belegt** = Papier liegt vor · **nur Buchung** = nur Kontoauszug · **fehlt** = Papier/Betrag nicht im Archiv ·
**nicht ansetzbar** = Fakt mit Grund · **offen** = Angabe ohne Papier, fremdes Konto oder Frage an den Steuerberater.

**Haushalt laut Papieren:** David, angestellt bei der Muster GmbH. Ehefrau (**Zusammenveranlagung: ja**, Davids Angabe vom
{STAND}), Kind A, geb. 01.02.2030. Wohnhaus selbst bewohnt.

**Bankdaten:** nur Davids Girokonto bei der Musterbank. Nicht darin: Konten der Ehefrau.

---

## 01 Lohn David (Anlage N) – `Nachweise\01_Lohn_David\` (1 Datei)

Lohnsteuerbescheinigung {JAHR} (LStB, `…_a1b2c3d4.pdf`, Zeitraum 01.01.–31.12.). Die Zeilen stehen mit der Nummer der Bescheinigung;
nicht genannte Zeilen sind leer.

| Posten | Betrag {JAHR} | Nachweis | Status |
|---|---:|---|---|
| Zeile 3: Bruttoarbeitslohn, Muster GmbH | 12.345,00 (12 × 1.028,75) | LStB `…_a1b2c3d4.pdf` | belegt |
| Lohnabrechnungen Januar–Dezember {JAHR} | Summen = LStB (Abgleich unter der Tabelle) | `…_a1b2c3d4.pdf` | belegt |
| Entfernung Wohnung–Büro | 12 km | Davids Angabe vom {STAND} | Angabe, kein Papier |
| Bürotage / Homeoffice-Tage | **90 Büro-Tage** (Di, Do) und **130 Homeoffice-Tage** (Mo, Mi, Fr). Rechnung: Kalender {JAHR} (Bundesland, ohne Feiertage) 100 / 150, abgezogen 25 Urlaubstage (davon 8 an Di/Do), 5 Krankheitstage (davon 2 an Di/Do) | Wochentage: Davids Angabe vom {STAND}; Urlaub und Krankheit: Davids Arbeitszeit-Erfassung | Angabe und eigene Zeiterfassung, kein Papier des Arbeitgebers |

**Abgleich LStB – zwölf Abrechnungen:** 12 × 1.028,75 = 12.345,00 = LStB Zeile 3. Keine Abweichung.

## 02 Ehefrau (falls Zusammenveranlagung) – `Nachweise\02_Ehefrau\` (1 Datei)

| Posten | Betrag {JAHR} | Nachweis | Status |
|---|---:|---|---|
| Arbeitslohn Beispiel KG | 500,00 brutto/Monat laut Vertrag | `…_b2c3d4e5.pdf` | **fehlt**: Lohnsteuerbescheinigung {JAHR} |

## 03 Kinder und Kinderbetreuung – `Nachweise\03_Kinder\` (1 Datei)

| Posten | Betrag {JAHR} | Nachweis | Status |
|---|---:|---|---|
| Kostenbeitrag Kindertagespflege | 1.200,00 (12 × 100,00) | `…_c3d4e5f6.pdf`, Zahlungen_{JAHR}.md (03) | belegt |

## 04 Vorsorgeaufwendungen und Versicherungen – `Nachweise\04_Vorsorge_Versicherungen\` (1 Datei)

| Posten | Betrag {JAHR} | Nachweis | Status |
|---|---:|---|---|
| Privathaftpflicht Musterversicherung AG | 77,70 (Lastschrift 15.03.{JAHR}) | `…_d4e5f6a7.pdf` | belegt |

**Zur Einordnung für den Steuerberater (nur Zahlen):** Kranken- und Pflegeversicherung laut LStB; daneben die übrigen
Versicherungen dieses Abschnitts mit Zahlung {JAHR}. Frage: Bleibt dafür innerhalb des Höchstbetrags noch ein Abzug?

## 05 Haushaltsnahe Dienstleistungen / Handwerker (§ 35a) – `Nachweise\05_Handwerker\` (1 Datei)

| Posten | Betrag | Nachweis | Status |
|---|---:|---|---|
| Beispiel Malerbetrieb, Rechnung vom 10.11.{JAHR}, Arbeitsanteil 300,00, **bezahlt 05.01.{FOLGEJAHR}** | 450,00 | `…_e5f6a7b8.pdf` | belegt; **bezahlt erst {FOLGEJAHR}** |

## 06 Kapitalerträge David (Anlage KAP) – `Nachweise\06_Kapitalertraege\` (1 Datei)

| Posten | Betrag {JAHR} | Nachweis | Status |
|---|---:|---|---|
| Musterbank Depot, Erträge | 12,34 | Zahlungen_{JAHR}.md (06) | nur Buchung; **Jahressteuerbescheinigung {JAHR} fehlt** |

## 07 Steuerberatung, Bescheide, Vereine, Spenden – `Nachweise\07_Steuerberatung_Bescheide_Spenden\` (1 Datei)

| Posten | Betrag | Nachweis | Status |
|---|---:|---|---|
| Steuerberaterrechnung Erklärung {VORJAHR} | 400,00 | `…_f6a7b8c9.pdf` | Rechnung belegt; **Zahlung nicht auf Davids Konten** |

## 08 Haus: öffentlich gefördert – **nicht ansetzbar** – `Nachweise\08_Haus_gefoerdert_nicht_ansetzbar\` (2 Dateien)

Fakt: Die Maßnahme ist öffentlich gefördert; die Kostenzusammenstellung des Energieberaters für die Förderstelle (`c9d0e1f2`)
führt die Rechnungen unten.

| Rechnung {JAHR} | Betrag | Zahlung {JAHR} | Nachweis (Rechnung + Förderliste) | Status |
|---|---:|---|---|---|
| Beispiel Heizungsbau, Schlussrechnung | 9.876,54 | 20.02.{JAHR} | `…_a7b8c9d0.pdf`; `c9d0e1f2` | gefördert – nicht ansetzbar |

## 09 Haus: Abgaben und Sachversicherungen – **nicht ansetzbar** – `Nachweise\09_Haus_Abgaben_Sachversicherung_nicht_ansetzbar\` (1 Datei)

| Posten | Betrag {JAHR} | Nachweis | Grund (Fakt) | Status |
|---|---:|---|---|---|
| Grundsteuer B Wohnhaus | 321,00 | `…_b8c9d0e1.pdf` | Abgabe auf das selbst bewohnte Haus | nicht ansetzbar |

---

## Fehlende Papiere (zu besorgen)

| # | Papier | Von wem |
|---|---|---|
| 1 | Lohnsteuerbescheinigung {JAHR} Ehefrau | Arbeitgeber der Ehefrau |

## Fragen an David (nur er kennt die Antwort)

1. Von welchem Konto wurde die Steuerberaterrechnung (400,00) bezahlt?

## Fragen an den Steuerberater

1. Handwerkerrechnung vom 10.11.{JAHR}, bezahlt 05.01.{FOLGEJAHR}: Erklärung {FOLGEJAHR}?

## Ausdrücklich nicht ansetzbar (Fakten)

- Geförderte Rechnungen {JAHR} (Abschnitt 08): über die Förderung abgerechnet.
- Grundsteuer (Abschnitt 09): Abgabe auf das selbst bewohnte Haus.

---

## Neu gegenüber dem Stand vom {VORSTAND}

| Neu | Belegter Grund, warum es damals fehlte |
|---|---|
| Privathaftpflicht (Abschnitt 04) | Das Papier `d4e5f6a7` hat kein Datum; sichtbar erst über die Akte. |
