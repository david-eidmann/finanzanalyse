---
name: steuererklaerungs-dokumente
description: >-
  Steuermappe für ein Jahr erstellen oder nachführen: alle Papiere und Zahlungen des Steuerjahres aus Archiv,
  Buchungen und Mail-Index vollständig durchgehen, Nachweise in den Ordner "Steuer <Jahr>" kopieren,
  Zusammenfassung mit Status je Posten, Kurzfassung für den Steuerberater (zwei Seiten), beide HTML-Seiten
  erzeugen und prüfen, Bericht mit Fehlliste und Fragen. Trigger: "/steuererklaerungs-dokumente",
  "Steuererklärung <Jahr> vorbereiten", "Unterlagen für den Steuerberater", "Steuermappe", "Steuerunterlagen".
---

# steuererklaerungs-dokumente

Ergebnis ist ein Ordner `C:\Users\david\Documents\Steuer <Jahr>\` in fester Form (wie die Mappe 2025): Gunnar gibt ihn an
den Steuerberater weiter. **Die Mappe geht an Dritte:** in jeder Datei des Ordners heißt die Person **David**, nie „Gunnar“
(der Generator bricht sonst ab). Gearbeitet wird im Repo `C:\data\privat\code\finanzanalyse` (`.venv\Scripts\papierkram …`,
in Git Bash vorher `PYTHONIOENCODING=utf-8`); Doku `docs/archiv.md`, `docs/akten.md`, `docs/data_model.md`.
**Keine Steuerberatung:** Fakten, Beträge, Daten, Belege; jede Wertung ist eine nummerierte Frage an den Steuerberater.

## Form der Mappe (fest)

- `00_Zusammenfassung_Steuer_<Jahr>.md` – vollständig, maßgeblich. Vorlage `vorlagen/00_Zusammenfassung_Steuer_JAHR.md`:
  Einstieg (Stand, Leser, „Keine Steuerberatung“, Aufbau, Status-Wörter, Haushalt laut Papieren, welche Bankdaten erfasst
  sind und welche nicht), `---`, nummerierte Abschnitte `## NN Titel – \`Nachweise\NN_Name\` (N Dateien)`, dann
  „Fehlende Papiere (zu besorgen)“ (Papier – von wem), „Fragen an David“, „Fragen an den Steuerberater“, „Ausdrücklich
  nicht ansetzbar (Fakten)“, „Neu gegenüber dem Stand vom …“ (nur beim Nachführen).
- **Jede Tabelle eines nummerierten Abschnitts hat als letzte Spalte `Status`** (sonst Abbruch). Wörter: **belegt** (Papier
  liegt vor) · **nur Buchung** · **fehlt** · **nicht ansetzbar** (mit Grund) · **offen** (Angabe ohne Papier, fremdes Konto,
  Frage an den Steuerberater). Ergänzender Text in der Zelle ist erlaubt („belegt; **bezahlt erst <Folgejahr>**“);
  die Markierung leitet der Generator ab (Vorrang: nicht ansetzbar, fehlt, nur Buchung, offen, belegt).
- `01_Kurzfassung_Steuerberater.md` – höchstens zwei Druckseiten, Vorlage `vorlagen/01_Kurzfassung_Steuerberater.md`:
  Kopf (Person, Veranlagung, Haushalt), „Zahlen <Jahr>“ (Thema – Posten – Betrag – Nachweis – Status), „Entscheidungen für
  den Steuerberater“, „Wird nachgereicht“, „Bewusst nicht angesetzt“. **Jeder Betrag, jedes Datum und jede Kennung der
  Kurzfassung steht auch in der Zusammenfassung** (sonst Abbruch). Keine Bemerkungen über Archiv, Suche oder Sitzung.
- `Nachweise\NN_Name\` – **Kopien** (nie verschieben) der Originale aus `daten\dokumente\<jahr>\` unter ihrem
  Archiv-Dateinamen (8 Hex-Zeichen vor der Endung). Im Text stehen Nachweise als `` `…_a1b2c3d4.pdf` `` (Link), Papiere, die nicht
  kopiert werden, als `` `a1b2c3d4` `` (wird „nicht in der Mappe“ markiert). Die Dateizahl in der Überschrift muss stimmen.
- `Nachweise\Zahlungen_<Jahr>.md` – Zahlungen, die nur als Buchung belegt sind, nach Abschnittsnummer (Vorlage
  `vorlagen/Zahlungen_JAHR.md`); im Text darauf verweisen mit `Zahlungen_<Jahr>.md (NN)`.
- Die beiden HTML-Seiten erzeugt nur der Generator (unten), nach **jeder** Änderung einer `.md`.
- Markdown, das der Generator kann: `#`–`###`, Absätze, `>`, `-`/`1.`-Listen, Tabellen, `**fett**`, `` `code` ``, `---`.
  Kein Kursiv, keine Links, kein HTML, keine Code-Blöcke; Kennungen nur in Backticks.

## Ablauf

0. **Vorab:** gibt es `daten\archivlauf.lock`, läuft ein Archivlauf: warten bzw. Gunnar fragen, nichts löschen. Jahr klären;
   gibt es `Steuer <Vorjahr>\`, deren Abschnitte als Gliederung nehmen und am Ende vergleichen. Gibt es die Mappe des
   Jahres schon, nachführen (Stand und „Neu gegenüber dem Stand vom …“), nicht neu anlegen.
1. **Ordner anlegen:** die drei Vorlagen kopieren, Platzhalter `{JAHR}` `{VORJAHR}` `{FOLGEJAHR}` `{STAND}` `{VORSTAND}`
   ersetzen, Beispielzeilen (Muster GmbH, Musterversicherung AG …) durch echte ersetzen. Abschnitte nach Bedarf (Lohn,
   Ehepartner, Kinder, Vorsorge/Versicherungen, Handwerker § 35a, Kapitalerträge, Photovoltaik, Betrieb, Steuerberatung/
   Bescheide/Spenden, Haus gefördert, Haus Abgaben …), Nummern lückenlos, je Abschnitt ein Ordner `Nachweise\NN_Name\`.
2. **Vollständig durchgehen, nicht nach Stichwörtern suchen** (die erste Mappe hat so Papiere übersehen). Mit Subagenten, je
   einer für eine Gruppe von Abschnitten; ihr Auftrag enthält die Regeln unten wörtlich. Quellen, alle nur lesend:
   - **jedes Dokument** des Steuerjahres und der ersten Monate des Folgejahres (`papierkram dokumente liste --json`, Kopf:
     Kategorie, Absender, Titel, Datum, Betrag) – je Dokument entscheiden: gehört es in die Mappe, in welchen Abschnitt;
   - **Dokumente ohne Datum** fallen durch jeden Jahresfilter: über die Akten erreichen (`akten/versicherung/*`,
     `akten/bank/*`, `akten/haus/*`: `akte.toml`, `notizen.md` nennen Kennungen und Beiträge; `papierkram akten list`);
   - **die Buchungen des Jahres** (Datenbank nur `sqlite3.connect("file:daten/finanz.db?mode=ro", uri=True)`, Tabellen in
     `docs/data_model.md`): Zahlungen mit steuerlicher Bedeutung ohne Papier → `Zahlungen_<Jahr>.md`;
   - **den Mail-Index** (`papierkram mail search --since <Jahr>-01-01 --until <Folgejahr>-06-30 --finance --json`, `mail show`).
3. **Erst das Papier lesen, dann fragen** (`papierkram dokumente zeige <ref> --text`): Arbeitsanteil einer Rechnung,
   Elternzeit, Zahltag stehen in Rechnung, Abrechnung, Buchung. Gunnar nur fragen, was kein Papier sagt: Entfernung zur
   Arbeit, Wochentage Büro/Homeoffice, ob selbst eingebaut wurde, Zweck unklarer Zahlungen, Zusammenveranlagung.
4. **Je Thema:**
   - **Lohn:** Lohnsteuerbescheinigung Zeile für Zeile mit Zeilennummer, gegen die zwölf Abrechnungen abgeglichen (Abgleich
     unter der Tabelle). Fehlen sie im Archiv: Gunnar lädt sie im Portal des Arbeitgebers herunter (ZIP). Das ZIP in einen
     leeren Scratch-Ordner entpacken, Monate und Bescheinigungen, die schon im Archiv liegen (auch als Scan), von Hand
     auslassen – das Programm erkennt nur byte-gleiche Dateien –, den Rest in einen eigenen Ordner legen;
     `papierkram dokumente intake "<Ordner>" --dry-run` zeigt Zahl und Kosten, der Lauf ohne `--dry-run` nur auf sein
     Wort (API, kostet Geld). Nicht `eingang`: das nähme alles mit, was sonst im Eingang liegt.
   - **Büro- und Homeoffice-Tage:** Wochentagsmuster von Gunnar; Kalender des Jahres für sein Bundesland ohne Feiertage,
     abzüglich Urlaub, Krankheit, Dienstreisen aus `C:\data\privat\code\arbeitszeiten\stechuhr`
     (`..\.venv\Scripts\python.exe -m stechuhr absences --since <Jahr>-01-01 --until <Jahr>-12-31`; Reisetage aus
     `… -m stechuhr units --since <Tag> --until <Tag>`, Beschreibung der Einheit). Feiertage des Bundeslands selbst
     ausrechnen (kein Kommando). Rechnung in die Tabelle (Kalender je Wochentag, Abzüge, Ergebnis). **Nur offiziell an Werktagen Gearbeitetes; Wochenend- oder andere inoffizielle Arbeitszeit nie
     nennen oder zählen, nie Zahlen nach ihrer Steuerwirkung vorschlagen** – die Mappe sagt, was war; der Steuerberater
     entscheidet, was angesetzt wird.
   - **Versicherungen/Vorsorge:** je Vertrag der im Jahr gezahlte Betrag aus Rechnung oder Buchung, daneben die bescheinigten
     Kranken-/Pflegebeiträge, und die Frage an den Steuerberater, ob die übrigen noch wirken – kein Urteil.
   - **Öffentlich geförderte Baumaßnahmen** (KfW, BAFA): Förderpapiere und die Kostenzusammenstellung des Beraters
     suchen; jede Rechnung darin → „nicht ansetzbar (gefördert)“ mit dem Förderpapier als Nachweis. Rechnungen derselben
     Baustelle, die nicht in der Liste stehen, einzeln beurteilen; reine Materialrechnungen haben keinen Arbeitsanteil.
   - **Zahlungsjahr zählt**, nicht Rechnungsjahr: Rechnungs- und Zahldatum nennen; ein in einem anderen Jahr bezahltes
     Papier gehört in die Erklärung jenes Jahres (so sagen, nicht als ansetzbaren Posten führen).
   - **Wer bezahlt hat:** steht die Zahlung nicht auf Gunnars Konten, so schreiben („Zahlung nicht auf Davids Konten“;
     „bezahlt von …“ nur auf sein Wort) und eine Frage an den Steuerberater stellen.
   - **Familie:** Papiere der Ehefrau nur bei Zusammenveranlagung, in ihrem Abschnitt; Papiere der Eltern oder Dritter
     bleiben draußen, außer sie belegen etwas für Davids eigene Erklärung.
5. **Nachweise kopieren** (`Copy-Item`, nie verschieben; Archiv-Dateiname behalten). Markdown über `temp_<name>` schreiben
   und umbenennen.
6. **Kurzfassung** aus der fertigen Zusammenfassung kuratieren (nur Zahlen, Entscheidungen, Nachzureichendes).
7. **Erzeugen und prüfen**, nach jeder Änderung:
   `py -3 .claude\skills\steuererklaerungs-dokumente\scripts\build_html.py "C:\Users\david\Documents\Steuer <Jahr>" --verboten Gunnar`
   Bricht mit Datei:Zeile ab und schreibt nichts, wenn Markdown nicht darstellbar ist, eine Abschnittstabelle keine Spalte
   Status hat, eine Dateizahl nicht stimmt, die Kurzfassung eine Zahl enthält, die in der Zusammenfassung fehlt, oder das
   Wort vorkommt. Am Ende: Verweise, aufgelöst, nicht aufgelöst (Kennungen), Dateien „nicht genannt“ – jede nicht aufgelöste
   Kennung muss gewollt sein. Druckprobe der Kurzfassung (höchstens 2 Seiten):
   `msedge --headless=new --no-pdf-header-footer --print-to-pdf=<scratch>\kurz.pdf "file:///C:/Users/david/Documents/Steuer%20<Jahr>/01_Kurzfassung_Steuerberater.html"`,
   Seiten zählen (`/Type /Page`). Drei Seiten: Kurzfassung kürzen, nicht das CSS ändern.
8. **Bericht** (unten).

## Bericht an Gunnar (deutsch, knapp)

- Pfad der Mappe; je Abschnitt Zahl der Nachweise und die Summen; Link-Zahlen des Generators, Druckseiten der Kurzfassung.
- **Zu besorgen:** Papier – von wem (aus „Fehlende Papiere“).
- **Fragen, die nur Gunnar beantworten kann** (höchstens 5, konkret).
- **Neu gegenüber der Vorjahresmappe** bzw. dem letzten Stand, falls es eine gibt.

## Regeln

- Archiv und Buchungen nur lesen: nie von Hand in `daten\` schreiben, Datenbank nur `mode=ro`; Tags, Akten und Ablage
  ändert dieser Skill nicht. Kein API-Aufruf (`eingang`, `intake`, `transkribieren` …) ohne Gunnars Anweisung.
- Nichts aus der Mappe ins Repo oder in git; nie `.env`, `settings.toml` oder Schlüssel lesen.
- In der Mappe heißt die Person David; keine internen Bemerkungen zu Archiv, Suche oder Sitzung in der Kurzfassung.
- Keine Steuer-, Anlage- oder Rechtsberatung, keine Zahlen nach Steuerwirkung; „nicht ansetzbar“ nennt Fakt und Grund.
- Subagenten bekommen diese Regeln und Schritt 2–4 in ihren Auftrag und liefern je Abschnitt: Posten, Betrag, Kennung,
  Datum, Zahldatum, Status, offene Fragen.
