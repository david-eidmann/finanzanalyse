# Übergabe: Generali Kfz-Haftpflicht DA-X 1818 – Beitragsentwicklung

Stand: 27.11.2026. Quelle: Thunderbird-Mails (alle Profile unter `%APPDATA%\Thunderbird\Profiles`,
~11 GB mbox), damals gescannt mit einem eigenen Skript `tools/thunderbird_scan.py`, PDFs per `pdftotext -layout`
(Git for Windows). Die PDFs liegen in [dokumente/](dokumente/); die Nummern in Klammern unten (z. B. 0721)
sind die laufenden Nummern jenes Mail-Scans, die Zuordnung zu den neuen Dateinamen steht im Abschnitt
„Dokumente“ am Ende. Stammdaten, Beiträge und Fristen stehen maschinenlesbar in [akte.toml](akte.toml).

Umzug 27.11.2026: Ordner `versicherung/generali_kfz/` → `akten/versicherung/generali_kfz/`, `HANDOVER.md` → diese
Datei, `quellen/` → `dokumente/` (umbenannt nach `JJJJ-MM-TT_<art>_<kurztitel>.pdf`). `tools/thunderbird_scan.py`
ist entfernt: das Mail-Modul ersetzt es (`papierkram mail index`, `papierkram mail search --fts '"DA-X 1818"'`,
`papierkram mail extract`, siehe docs/mail.md); die alte Fassung steht in der Git-Historie (Commit f807fa3).

## Vertrag

- Generali Deutschland Versicherung AG, VSNR **560-K-984367840**, Pkw **DA-X 1818**, Mercedes A 150 (169), EZ 13.01.2006,
  auf VN zugelassen 18.01.2021. Nur **Kfz-Haftpflicht "Optimal"**, keine Kasko, **kein Rabattschutz**.
- Vermittler: Heiko Vogler, DVAG Groß-Umstadt (heiko.vogler@dvag.de, 06078 75880).
- Fahrer laut Police: ab 23 bis unter 60 Jahre, beliebige berechtigte Person (Antrag 2021: VN + Partnerin).
- Vertrag enthält eine **"Sondereinstufung"** beim SF-Rabatt → bei Versichererwechsel wird nur die schadenfreie Zeit
  bestätigt, nicht die Sondereinstufung.

## Beitragsentwicklung (jährlich, inkl. 19 % VersSt)

| Gültig ab | Beitrag | SF / Satz | RK | Quelle |
|---|---|---|---|---|
| 02/2021 | 599,16 € | SF 4 / 49 % | R5, TK 16 | Antrag 12.02.2021 (0721); gewählt: günstigstes Angebot ohne Rabattschutz (mit RS wären es 799,93 €, 0800) |
| 2022–2023 | ? | ? | ? | keine Rechnungen in den Mails |
| 2024 | ≈1.011 € (zurückgerechnet) | SF 2 / 56 % | R5 | Rechnung 28.11.2024 (0658) |
| 01.01.2025 | 1.125,68 € | SF 3 / 52 % | R5 | Rechnung 28.11.2024 (0658); Vergleichsbeitrag ohne Tarifänderung 938,86 € |
| 01.01.2025 (neu, 23.05.2025) | **1.831,97 €** | SF 3 / 52 % | R5 | Neueinstufung (0557), Nachbelastung **706,29 €** am 06.06.2025 |
| 01.01.2026 | 1.907,75 € | SF 4 / 49 % | R6 | Rechnung 28.11.2025 (0886); Vergleichsbeitrag 1.726,27 € |
| 01.01.2027 | **2.023,95 €** | SF 5 / 46 % | R7 | Rechnung 26.11.2026 (0945); Vergleichsbeitrag 1.790,95 € |

## Ursachen (×3,38 von 2021 bis 2027)

1. **×1,63 Strafaufschlag Mai 2025:** Generali bat per Mail (14.02. + Erinnerung 25.02.2025, Frist 05.03.2025) um
   Kilometerstand/Nutzung. Nicht beantwortet → Neueinstufung. Schreiben sagt ausdrücklich, man wolle die Erhöhung
   "gerne ersparen", Rückmeldung weiterhin erwünscht. **Vermeidbar.**
2. **×~2,1 Tarif + Regionalklasse:** jährliche Tarifanpassungen (2022–2024 ≈ ×1,48, 2025 ×1,20, 2026 ≈ ×1,10, 2027 ≈ ×1,13)
   und R5 → R6 → R7.
3. **Rückstufung SF 4 → SF 2 (2021 → 2024):** passt zu einem gemeldeten Schaden 2022/2023 (Unfall der Mutter mit DA-X 1818,
   Details nicht bekannt). Wirkt 2027 nicht mehr: SF 5 / 46 % ist besser als 2021.

Ohne Aufschlag läge 2027 bei ≈ 2.024 / 1,63 ≈ **1.240 €**. Marktvergleich (nicht aus Unterlagen, grobe Einschätzung):
600–900 €.

## Kilometerstand

- 104.438 km am 19.03.2024 (letzter Stand bei Generali), **117.894 km am 27.11.2026** (Gunnar) →
  13.456 km in ~2,7 Jahren ≈ **5.000 km/Jahr** (Vertrag 2024: bis 12.000 km).

## Zweites Fahrzeug / Rabattschutz-Verwechslung

- Die Erinnerung "wurde wegen Zusatzleistung nicht hochgestuft" betrifft **DA-V 200** (Staudengärtnerei, mit
  Rabattschutz), **nicht** DA-X 1818. Einzelheiten seit 29.11.2026 in den eigenen Akten
  [versicherung/generali_kfz_staudengaertnerei](../generali_kfz_staudengaertnerei/notizen.md) (DA-V 200) und
  [versicherung/aachenmuenchener_kfz](../aachenmuenchener_kfz/notizen.md) (Vorgänger DA-B 1089).

## Antrag Tarifumstellung ab 01.01.2027 (Stand 30.11.2026)

- Herr Vogler hat am 30.11.2026 einen Antrag zur Unterschrift geschickt (Vorschlags-Nr. VJUZGLWG3, Link gültig bis
  18.01.2027; im Archiv `2026-11-30_generali-kfz-antrag-optimal-2027_e633972e`): Haftpflicht Optimal, Tarif 07/2026,
  **595,56 €/Jahr**, 6.000 km/Jahr, SF 4 / 50 %, R6, TK 16, Fahrer „Sonstige“ ab 23 (keine Obergrenze genannt),
  Kundenbonus, Unfallbonus und VSP-Bonus je 10 % (hängen an den anderen Generali-Verträgen). Noch nicht unterschrieben.
- Abweichung zur Rechnung vom 26.11.2026 (ab 01.01.2027 SF 5 / 46 %, R7): Der Antrag nennt den Stand von 2026.
  Herr Vogler per WhatsApp am 30.11.2026 auf die Frage, ob 2027 wieder SF 5 gilt: „Das wird dann automatisch
  umgestellt“. Zur Regionalklasse (R6/R7) und zum Beitrag nach der Umstellung gibt es keine Aussage → der Betrag im
  Versicherungsschein kann von 595,56 € abweichen.
- Eine schriftliche Antwort auf die vier Fragen der Mail vom 27.11.2026 (Rücknahme der Neueinstufung, Erstattung,
  Schadenhistorie, SF bei Wechsel) liegt nicht vor.

## Offene Punkte

- [x] Mail an Heiko Vogler mit Kilometerstand abgesendet (27.11.2026).
- [x] Rücknahme der Neueinstufung: Vogler-Büro 01.12.2026 („Korrektur Fahrleistung KFZ“), Nachträge der Generali vom
      01.12.2026 (Mails 02.12.2026, noch nicht im Archiv): Fahrleistung rückwirkend ab 01.01.2026 auf höchstens
      6.000 km, Beitrag 2026 neu **1.005,94 €** (SF 4 / 49 %, R6), Gutschrift **901,81 €** aufs Sparkassenkonto
      (das Schreiben über 72,65 € soll laut Vogler ignoriert werden). **2025 wird nicht korrigiert** (laut Vogler).
      Neue Beitragsrechnung 2027 angekündigt.
- [ ] Gutschrift 901,81 € auf dem Konto prüfen.
- [ ] Nach Unterschrift: Versicherungsschein prüfen (SF 5, Regionalklasse, Beitrag, Fahrleistung 6.000 km,
      Fahreralter); Widerruf 14 Tage ab Zugang.
- [ ] **Fahreralter prüfen:** DA-X 1818 nur für Fahrer < 60 (außer bei Vertragsbeginn mitversichert). Falls die Mutter
      bei Vertragsbeginn 02/2021 schon ≥ 60 war → Risiko Nachforderung/Vertragsstrafe, offen klären.
- [ ] Welche Schäden über welchen Vertrag reguliert wurden.
- [ ] Vergleichsangebote einholen; SF-Klasse beachten, die ein Neuversicherer ohne Sondereinstufung anerkennt.
- [ ] **Sonderkündigungsrecht wegen Beitragserhöhung bis 26.12.2026** (Rechnung S. 3: „innerhalb eines Monats, nachdem
      Sie diese Rechnung erhalten haben“; per Mail erhalten 26.11.2026). Kündigung muss bis dahin eingegangen sein. Der reguläre
      Stichtag 30.11. ist damit nicht maßgeblich. Neuer Versicherer ab 01.01.2027.
- [ ] Rechnungen 2022–2024 fehlen (vermutlich Papierpost) – ggf. aus Kundenportal / Kontoauszügen ergänzen.

## Mail-Entwurf an Heiko Vogler

**An:** heiko.vogler@dvag.de
**Betreff:** Kfz-Versicherung DA-X 1818 (560-K-984367840) – Kilometerstand und Beitragserhöhung

Hallo Herr Vogler,

ich habe die Beitragsrechnung der Generali für meine Kfz-Haftpflicht (DA-X 1818, Mercedes A 150) für 2027 bekommen: 2.023,95 EUR, nur Haftpflicht ohne Kasko. Das kommt mir sehr hoch vor.

Zur Entwicklung:
- 2021 (Antrag): 599,16 EUR, SF 4 (49 %)
- 2025 laut Rechnung vom November 2024: 1.125,68 EUR, SF 3 (52 %)
- Im Mai 2025 hat die Generali den Vertrag neu eingestuft, weil der Fragebogen zum Kilometerstand nicht beantwortet war: 1.831,97 EUR (Nachbelastung 706,29 EUR)
- 2026: 1.907,75 EUR, SF 4 (49 %)
- 2027: 2.023,95 EUR, SF 5 (46 %)

Den Kilometerstand reiche ich hiermit nach: **117.894 km am 27.11.2026**. Zuletzt hatte die Generali 104.438 km am 19.03.2024. Das sind 13.456 km in gut zweieinhalb Jahren, also nur rund 5.000 km im Jahr. Ich fahre damit deutlich weniger als die vereinbarten 12.000 km im Jahr.

Bemerkenswert finde ich, dass ich 2027 mit SF 5 (46 %) besser eingestuft bin als 2021 mit SF 4 (49 %), der Beitrag aber trotzdem von 599 EUR auf 2.024 EUR gestiegen ist. Selbst ohne die Neueinstufung vom Mai 2025 hätte sich der Beitrag etwa verdoppelt.

Dazu habe ich folgende Fragen:

1. Können Sie die Neueinstufung vom Mai 2025 mit dem Kilometerstand rückgängig machen? Laut dem Schreiben der Generali war die Erhöhung genau deshalb erfolgt. Wird der zu viel gezahlte Beitrag für 2025 und 2026 erstattet?
2. Ist der Beitrag von 2.023,95 EUR für 2027 dann überhaupt noch gerechtfertigt? Wie hoch wäre er mit korrekter Fahrleistung? Wäre bei rund 5.000 km im Jahr eine niedrigere Fahrleistungsstufe (z. B. bis 6.000 km) möglich?
3. 2021 war ich in SF 4, Anfang 2024 nur noch in SF 2. Meine Mutter hatte mit beiden Fahrzeugen (DA-X 1818 und DA-V 200 bzw. dem Vorgängerfahrzeug) einen Unfall. Ich weiß nicht mehr genau, was jeweils gemeldet wurde. Können Sie mir sagen, welche Schäden über welchen Vertrag reguliert wurden und ob die Rückstufung bei DA-X 1818 daher kommt? Würde sich ein Rabattschutz für DA-X 1818 jetzt noch lohnen?
4. Die Generali hat den Tarif jedes Jahr deutlich angehoben, und die Regionalklasse ist von R5 auf R7 gestiegen. Haben Sie ein günstigeres Angebot? Sonst würde ich mein Sonderkündigungsrecht wegen der Beitragserhöhung nutzen und zum 01.01.2027 wechseln. Welche SF-Klasse würde mir ein anderer Versicherer bestätigen, wenn die Sondereinstufung dort nicht gilt?

Laut Rechnung kann ich innerhalb eines Monats nach Erhalt kündigen. Die Rechnung kam am 26.11.2026, die Frist läuft also bis 26.12.2026. Damit ich vorher noch vergleichen kann, wäre ich für eine Rückmeldung bis zum 11.12.2026 dankbar.

Viele Grüße,

David Eidmann

## Dokumente (alte → neue Namen)

Umbenannt am 27.11.2026. Datum = Briefdatum, sonst Eingang der Mail. Nicht alle Dokumente gehören zum
Vertrag DA-X 1818: 0188/0620 betreffen DA-V 200 (Firma), 0704 den Vertrag DA-B 1089 (AachenMünchener); seit
29.11.2026 sind sie im Archiv den Akten `versicherung/generali_kfz_staudengaertnerei` bzw.
`versicherung/aachenmuenchener_kfz` zugeordnet, nicht mehr dieser.

| Nr. | alter Name in `quellen/` | neuer Name in `dokumente/` |
|---|---|---|
| 0188 | `0188_2025-03-20_Staudengaertnerei Eidmann_ KFZ-Angebot.pdf` | `2025-03-20_angebot_da-v-200-staudengaertnerei.pdf` |
| 0557 | `0557_2025-05-26_VSNR__DA-X 1818.pdf` | `2025-05-23_police_nachtrag-neueinstufung.pdf` (aktualisierter Versicherungsschein, Brief vom 23.05.2025) |
| 0620 | `0620_2025-03-27_Staudengaertnerei Eidmann_KFZ-Antrag.pdf` | `2025-03-27_antrag_da-v-200-staudengaertnerei.pdf` |
| 0658 | `0658_2024-11-28_VSNR__DA-X 1818.pdf` | `2024-11-28_rechnung_beitrag-2025.pdf` |
| 0704 | `0704_K-Police.pdf` | `2019-08-05_police_da-b-1089-aachenmuenchener.pdf` (Nachtrag, Brief vom 05.08.2019) |
| 0721 | `0721_2021_02_12 Eidmann_David KFZ-Antrag für Ihre Unterlagen.pdf` | `2021-02-12_antrag_da-x-1818.pdf` |
| 0800 | `0800_2021-01-18_Eidmann David KFZ Angebot HP.pdf` | `2021-01-18_angebot_haftpflicht.pdf` |
| 0800 | `0800_2021-01-18_Eidmann_David KFZ Angebot HP+RS_.pdf` | `2021-01-18_angebot_haftpflicht-rabattschutz.pdf` |
| 0800 | `0800_2021-01-18_Eidmann_David KFZ Angebot TK+RS.pdf` | `2021-01-18_angebot_teilkasko-rabattschutz.pdf` |
| 0800 | `0800_2021-01-18_Eidmann_David KFZ Angebot TK.pdf` | `2021-01-18_angebot_teilkasko.pdf` |
| 0800 | `0800_Bausteine Kfz (KPKDE-HI) (1).pdf` | `2021-01-18_sonstiges_bausteine-kfz-produktuebersicht.pdf` (Produktübersicht ohne Datum, Datum der Mail) |
| 0886 | `0886_2025-11-28_VSNR_984367840_DA-X 1818.pdf` | `2025-11-28_rechnung_beitrag-2026.pdf` |
| 0945 | `0945_2026-11-26_VSNR_984367840_DA-X 1818.pdf` | `2026-11-26_rechnung_beitrag-2027.pdf` |
