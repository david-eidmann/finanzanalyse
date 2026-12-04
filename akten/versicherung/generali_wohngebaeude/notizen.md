# Wohngebäude (nur Feuer) Groß-Umstädter-Str. 20, Generali 560-PK-010062101346

Stand: 03.12.2026. Grundlage: Archivdokumente (Ids = erste 8 Stellen) und die importierten Bankbuchungen.
Stammdaten und Beiträge maschinenlesbar in [akte.toml](akte.toml).

## Vertrag

- Generali Deutschland Versicherung AG, „Vermögenssicherungspolice Wohngebäudeversicherung“, Nr. **560-PK-010062101346**
  (in Mails „010.062.101.346“), Versicherungsort Groß-Umstädter-Str. 20, 64823 Groß-Umstadt. Vermittler DVAG, Heiko Vogler.
- Versichert ist **nur Feuer** (Brand, Blitzschlag, Explosion, Implosion, Verpuffung) zum gleitenden Neuwert, Grundlage
  **120 qm** Wohnfläche (526ad354, 1ddaba16, 7e9b5cd4). Leitungswasser, Sturm/Hagel und Elementar stehen in keiner Rechnung.
- Versicherungsnehmer war der Vater; Wechsel auf Gunnar ab **01.04.2024** beantragt (37a5bb66, Formular im Archiv ohne
  Unterschriften; laut DVAG-Mail vom 25.04.2024 sollte es unterschrieben zurück). Die Rechnung 2025 ist an Gunnar
  adressiert, der Wechsel ist also durchgeführt.
- Versicherungsjahr 01.05.–01.05., jährliche Lastschrift am 01.05. (Gläubiger-ID DE05ZZZ00000028688, Mandat
  00MREF000000010971839) von einem Konto bei der Raiffeisen-Volksbank Miltenberg, dessen Inhaber laut Rechnung 2025
  nicht Gunnar ist. Keine Buchung in den importierten Konten.

## Beiträge

| Zeitraum | Beitrag/Jahr | Neuwertfaktor | Beleg |
|---|---|---|---|
| 01.05.2024–01.05.2025 | 398,94 € | 26,1 | 526ad354 (an den Vater, handschriftlich: Fachwerkhaus, Aufstockung, „Termin Übergabe“, „Konto ab“) |
| 01.05.2025–01.05.2026 | 408,13 € | 26,7 | 1ddaba16 |
| 01.05.2026–01.05.2027 | **424,98 €** | 27,8 | 7e9b5cd4 (auch per Mail 09.03.2026) |

## Zweiter Vertrag am selben Ort (Vater, keine Akte)

- Generali **560-PK-010062083719**, ebenfalls nur Feuer, **100 qm**, Versicherungsnehmer der Vater, 148,99 € (2024/25,
  1837f96c) und 152,39 € (2025/26, a2b92698), gleiche Mandatsreferenz. Die DVAG-Übersicht vom 30.11.2024 (d0e15fe9) führt
  ihn als „Wohngebäude, Beginn 18.05.2011“ des Vaters; die Detailübersicht ca8390f6 (Einfamilienhaus Baujahr 1964, 100 qm,
  Garage/Carport, Nebengebäude) passt nach Wohnfläche zu diesem Vertrag, eine Nummer steht darauf nicht.
- Welche Gebäude auf dem Grundstück die beiden Verträge jeweils decken, steht in keinem Papier.

## Fakten zur Deckung (Entscheidung Gunnar)

- Beide Verträge decken nur Feuer. Leitungswasser, Sturm/Hagel und Elementar sind laut allen Rechnungen und laut
  ca8390f6 („Leitungswasser: Nein, Sturm: Nein, Hagel: Nein, Elementar: Nein“) nicht versichert.
- Die PV-Anlage (10,2 kWp, in Betrieb seit 09.09.2024) kommt in keiner Rechnung vor; das Wechselformular nennt
  „Wohngebäudeversicherung und Photovoltaik, soweit vorhanden“. Eine eigene PV-Versicherung ist im Archiv nicht zu finden.
- Grundlage sind 120 qm. Die Hausratversicherung (versicherung/generali_hausrat_haftpflicht_unfall) nennt 180 qm. 2024
  liefen Aufstockung und Umbau (SVLFG-Schreiben 85007f55); ob die Wohnfläche dem Versicherer gemeldet wurde, ist nicht belegt.
- Bezahlt wird von einem Konto, das nicht Gunnar gehört.

## Was fehlt

- [ ] Versicherungsschein mit Beginn, Laufzeit, Kündigungsfrist und den Bedingungen (VGB).
- [ ] Unterschriebene Fassung des Wechselantrags / Bestätigung des Versicherungsnehmerwechsels (Nachtrag).
- [ ] Mail-Anhang „2026-03-09_VSNR_010.062.101.346.pdf“ (Mail 40017) – vermutlich dieselbe Rechnung wie 7e9b5cd4.

## Entwurf: Mail an die DVAG (04.12.2026, noch nicht verschickt)

An den DVAG-Vermittler (Adresse wie in `versicherung/generali_kfz`). Antwort und Unterlagen ins Archiv
(`inbox\`), dann diese Akte nachziehen.

```text
Betreff: Wohngebäude 560-PK-010062101346 und Haftpflicht 560-PK-010117344306 – PV-Anlage, Wohnfläche, Deckung

Hallo Herr Vogler,

zu meiner Wohngebäudeversicherung (nur Feuer, 560-PK-010062101346, Groß-Umstädter Str. 20, 64823
Groß-Umstadt) und meinem Generali-Bündel mit Privathaftpflicht (560-PK-010117344306) habe ich ein paar
Fragen. Bitte klären Sie sie mit der Generali und antworten Sie mir schriftlich.

1. PV-Anlage: Auf dem Haus ist seit 09.09.2024 eine Photovoltaikanlage mit 10,2 kWp in Betrieb, die ins
   Netz einspeist. Ist sie der Generali gemeldet? Falls nicht, melden Sie sie bitte hiermit an.
   a) Ist die Anlage in der Wohngebäudeversicherung gegen Feuer mitversichert, und ist ein Brand am Haus,
      den ein Defekt der Anlage auslöst, gedeckt?
   b) Ist die Anlage einschließlich der Einspeisung in meiner Privathaftpflicht eingeschlossen?
2. Wohnfläche: Die Wohngebäudeversicherung rechnet mit 120 qm. 2024 wurde das Haus aufgestockt und
   umgebaut; meine Hausratversicherung nennt 180 qm. Bitte prüfen Sie, ob die Versicherungssumme noch
   stimmt und keine Unterversicherung besteht, und nennen Sie mir den Beitrag mit der richtigen Fläche.
3. Angebot: Was kosten zusätzlich
   a) die Sparten Leitungswasser, Sturm/Hagel und Elementar in der Wohngebäudeversicherung,
   b) eine eigene Photovoltaikversicherung (Allgefahren inkl. Ertragsausfall) –
   oder ist die Anlage über (a) mit abzudecken?
4. Unterlagen: Bitte schicken Sie mir den aktuellen Versicherungsschein der Wohngebäudeversicherung mit
   den Versicherungsbedingungen (VGB) und die Bestätigung des Versicherungsnehmerwechsels auf mich
   (beantragt zum 01.04.2024).
5. Zahlung: Der Beitrag wird über ein älteres Mandat von einem Konto bei der Raiffeisen-Volksbank
   Miltenberg eingezogen. Welches Konto ist das genau? Ich möchte künftig von meinem eigenen Konto zahlen –
   bitte schicken Sie mir dafür ein SEPA-Mandat.

Vielen Dank und viele Grüße
[Name]
```

## Dokumente dieser Akte

526ad354, 1ddaba16, 7e9b5cd4, 37a5bb66.
