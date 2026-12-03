---
name: kontoauszuege
description: >-
  Gunnars Konten prüfen (Routine): neue Bankdateien aus daten/inbox/ und dem Download-Ordner
  finden, importieren, Abdeckung und Saldenabgleich prüfen, offene Buchungsfälle vorlegen,
  kategorisieren, wiederkehrende Zahlungen und Auffälligkeiten auswerten, Vertragsfristen und
  Fehlliste ansehen, Sicherung prüfen, kurzer Bericht mit wenigen konkreten Bitten. Trigger:
  "/kontoauszuege", "check die Konten", "neue Kontoauszüge", "Konten prüfen", "was kostet mich
  unnötig Geld", "ist alles abgedeckt".
---

# kontoauszuege

Alles läuft über die CLI `papierkram` (Alias `finanz`) im Repo `C:\data\privat\code\finanzanalyse`
(`.venv\Scripts\papierkram …`; in Git Bash vorher `PYTHONIOENCODING=utf-8`). Doku: `docs/banking.md`,
`docs/depot.md`, `docs/analysis.md`, `docs/akten.md`, `docs/backup.md`. Für JSON-Ausgabe `--json`
anhängen, wo es das Kommando kennt. Gunnar führt keine Ablage und pflegt nichts von Hand: Der
Agent erledigt die Routine und fragt nur gezielt. Mails und Fristen aus der Post: Skill `/mails`.

## Ablauf

0. **Zuerst `papierkram eingang --dry-run`:** zeigt für Gunnars schnellen Eingang `inbox\` (und `daten\inbox\`) je Datei den Weg
   (Bankimport, Archiv, bleibt liegen mit Grund) und ändert nichts. Ein echtes `papierkram eingang` (ohne `--dry-run`, ohne `--lokal`)
   nur auf Gunnars Anweisung (es kann Dokumente an die API senden und kostet Geld); Bankdateien allein importiert weiter `import --inbox`.
1. **Neue Bankdateien finden.** Suchen in `daten\inbox\` und in `%USERPROFILE%\Downloads`:
   - Sparkasse-Export: `*-umsatz*.CSV` (Format CSV-CAMT)
   - Sparkasse-Kontoauszug als PDF: `Konto_*-Auszug_*.pdf`, `…Jahresauszug…` (Darlehen)
   - Consorsbank: `Umsatzübersicht_*.csv` (Verrechnungskonto), `Depotübersicht_*_Kompakt_*.csv` (Depot)

   Was in Downloads liegt, **zuerst Gunnar nennen** (Name, Größe, Datum), dann nach
   `daten\inbox\` kopieren (`Copy-Item`, nie verschieben, nie etwas aus Downloads löschen). Depot-Dateien
   gehen nicht in den Eingang, sondern direkt in Schritt 2. **Nie gefilterte Exporte importieren**
   (nach Text oder Umsatzart gefiltert, z. B. nur Belastungen): sie verschmelzen verschiedene Zahlungen
   (`docs/banking.md`, „Grenzen“). Der Import warnt bei „nur Belastungen/Gutschriften“; so eine Datei
   nicht importieren bzw. Gunnar um einen ungefilterten Export bitten.
2. **Importieren.** `papierkram import --inbox` (importierte Dateien verschwinden aus dem Eingang, nachdem
   die Archivkopie per Hash geprüft ist). Je Datei: Format, Konto, neue Buchungen, Warnungen; abgelehnte
   Dateien bleiben liegen – Grund berichten. „übersprungen – keine Bankdatei“ ist ein Schreiben, kein
   Fehler (→ Schritt 3, Eingang: Dokumente). Depot: `papierkram depot import <Datei>`, danach
   `papierkram depot status` (Gesamtwert, Veränderung zum vorigen Stand, neue/entfallene Positionen).
   Imports sichern automatisch.
3. **Stand prüfen.** `papierkram status` (bzw. `--json`). Je Konto lesen:
   - **Abdeckung/Lücken:** Zeiträume „vollständig abgedeckt“ vs. Lücken und „nur aus gefiltertem Export“.
   - **Stille/geschlossen:** „Hinweis: seit … keine Datei/Buchung mehr“ heißt: neuen Export erbitten – oder das
     Konto ist zu. Ist die Schließung belegt (Schlussauszug, Bestätigung der Bank, Akte `akten/bank/…`), Gunnar
     `papierkram konto schliessen <Nummer> --am <Tag>` vorschlagen und **erst auf sein Wort** ausführen (nie vor der
     letzten Buchung). Ein geschlossenes Konto zeigt „geschlossen am …“; „Lücke bis zur Schließung“ = Schlussauszug
     bzw. letzter Export fehlt. Lehnt der Import eine Datei ab, weil das Konto geschlossen ist: fragen, ob die Datei
     dazugehört; nur auf sein Wort `papierkram konto oeffnen <Nummer>`.
   - **Saldenabgleich:** „stimmt“ ist ok; Abweichung nennen (Betrag, Zeitraum); **„NICHT GEPRÜFT“ ist
     nicht ok**, sondern fehlender Nachweis – als nicht geprüft berichten, nie als in Ordnung.
   - **Buchungen nach dem letzten bekannten Kontostand:** wie weit reicht der Nachweis, wie viele
     Buchungen liegen dahinter.
   - **Eingang:** Dokumente („inbox_documents“), die dort warten, gehören ins Dokumentenarchiv:
     `papierkram dokumente intake <Datei>` (Skill `/dokumente`; ruft die Claude-API und kostet Geld: nur auf
     Gunnars Anweisung, vorher `--dry-run`; Vertrauliches `--lokal`). Mit Akte: `papierkram akten add <Datei>
     --akte <bereich/akte>` (Akte raten, im Zweifel fragen; fehlt sie: `papierkram akten new`).
4. **Offene Buchungsfälle.** `papierkram booking cases` (bzw. `--json`). Je Fall mit Belegen vorlegen
   (Buchungs-Id, Tag, Betrag, Konto, welche Dateien sie führen oder nicht führen) und eine Empfehlung
   geben: dieselbe Zahlung (`papierkram booking merge <id> <id>`), echt (`booking confirm <id>`) oder
   verschiedene Zahlungen (`booking confirm <id> <id>`). **Ausführen nur nach Gunnars Entscheidung.**
   Nach Änderungen ggf. `papierkram booking derive`.
5. **Kategorisieren und auswerten.**
   - `papierkram categorize`: Anteil „unklar“ (Anzahl und Umsatz), Regeln ohne Treffer.
   - Unklarer Rest: `papierkram categorize --unclear 30`, einzelne mit `papierkram categorize --explain <Id>`.
     Daraus **Regeln vorschlagen** (Gegenpartei, Muster, Kategorie, Position vor allgemeineren Regeln).
     Regeln stehen in den committeten Dateien `regeln\regeln.toml` (geordnet, erste Treffer gewinnt) und
     `regeln\kategorien.toml`; nach Gunnars Okay dort eintragen und `papierkram categorize` erneut laufen
     lassen. Einzelfälle: `--set <Id> "Pfad"` (manuell, wird von Regeln nie überschrieben; `--unset`
     entfernt).
   - Reihenfolge: `papierkram recurring`, `papierkram findings` und `papierkram report` frischen selbst auf, was sie
     brauchen (Akten-Index, Kategorien nach den Regeldateien, Verknüpfung Buchung–Akte); `papierkram akten sync`
     und `papierkram categorize` müssen dafür nicht vorher laufen. `papierkram categorize` braucht es für die
     Übersicht des unklaren Rests und nach jeder Regeländerung; `papierkram akten missing` (Schritt 6) liest den
     Stand des letzten dieser Läufe, also erst danach aufrufen.
   - `papierkram recurring`: laufende Serien mit Intervall, Betrag, Jahreskosten und Preisstufen (mit Datum);
     `--all` zeigt auch beendete. Einen Merker „seit der letzten Prüfung“ gibt es nicht: neu ist der Status
     „neu“ (erste Zahlung in den letzten 100 Tagen der Daten), verändert ist eine Preisstufe mit Datum nach
     der letzten Prüfung. Eine Serie im Detail: `--key <Schlüssel>`.
   - `papierkram findings`: die **offenen** Auffälligkeiten nach Jahreswirkung × Sicherheit. Was Gunnar
     entschieden hat, verschwindet aus der Liste (`--all` zeigt es wieder) – offen heißt also: noch nicht
     mit ihm geklärt; einen eigenen Merker „neu seit der letzten Prüfung“ gibt es nicht. Belege zu einer:
     `papierkram findings <Schlüssel>` (auch Rang oder Schlüsselanfang). Gunnars Entscheidung festhalten nur auf
     sein Wort: `papierkram findings <Schlüssel> --decide gewollt|erledigt|falsch [--note …]`
     (`--decide offen` nimmt sie zurück).
   - `papierkram report` erzeugt den HTML-Bericht unter `<Datenverzeichnis>\reports\`; Pfad nennen. Mit `--json`
     die Zahlen für den Bericht.
6. **Verträge.** `papierkram akten list`: Fristen in den nächsten 60 Tagen (Kündigung, Beitragsanpassung,
   Ablauf) mit Datum nennen. `papierkram akten missing`: nur die obersten Einträge der Fehlliste (was fehlt,
   wozu, wo es vermutlich liegt).
7. **Sicherung.** Importe sichern selbst. Von Hand `papierkram backup run`, wenn nichts importiert wurde
   und die letzte Sicherung alt ist oder Daten sonst geändert wurden (Kategorien, Entscheidungen,
   Fälle); danach `papierkram backup verify` (monatlich oder nach Auffälligkeiten `--full`). Meldet die Cloud
   „Laufwerk G:\ fehlt“ oder „Kennung passt nicht“: lokale Sicherung entstand trotzdem; Gunnar bitten,
   Google Drive zu starten – **nie** `--adopt-cloud` ohne seine ausdrückliche Zustimmung.
8. **Bericht** (unten). Danach nichts weiter anstoßen.

## Bericht an Gunnar (deutsch, knapp)

- Eine Zeile: Zeitraum, was importiert wurde (Dateien, neue Buchungen), Stand der Konten.
- **Auffälligkeiten zuerst**, nach Jahreswirkung: Was, Euro pro Jahr, Beleg in einem Satz
  (Gegenpartei, Intervall, Preisstufe von … auf …). Neues vor Bekanntem.
- **Handeln/Fristen** mit Datum (Akten, Beitragserhöhungen, Mahnungen).
- **Was fehlt:** Lücken, Konten „NICHT GEPRÜFT“, Buchungen nach dem letzten Kontostand, offene Fälle,
  unklarer Anteil.
- **Nicht geprüft:** ausdrücklich nennen, was nicht angesehen wurde (Konto ohne neue Datei, übersprungene
  Schritte, Fehler).
- Am Ende **höchstens 3–5 konkrete Bitten**, je präzise („Bitte die Kontoauszüge 05–11/2026 als PDF
  aus dem ePostfach laden und in Downloads lassen“, „Soll ich die Buchungen 123/456 zusammenführen?“).
  Eine genaue Bitte schlägt eine Checkliste. Keine Kontonummern, IBANs oder Namen Dritter im Bericht;
  Konten als „Girokonto Sparkasse“ o. ä.

## Nie

- In `daten\` von Hand schreiben oder löschen (nur über `papierkram`; Eingang: Dateien hineinkopieren ist
  erlaubt). Nie `git clean` (schon gar nicht `-x`: löscht `daten\`).
- Bankdaten, Auszüge, Datenbank, Mails oder Schlüssel committen oder ins Repo kopieren. Committet
  werden nur Regeldateien (`regeln\`) und Akten – und auch das nur auf Gunnars Wunsch.
- Den Sicherungsschlüssel anzeigen, kopieren oder ausgeben (`papierkram backup key show` gehört Gunnar).
- Buchungen ohne Gunnars Entscheidung zusammenführen oder bestätigen; Entscheidungen zu Auffälligkeiten
  für ihn treffen; `settings.toml` ändern.
- Anlage- oder Rechtsberatung: Fakten, Beträge und Fristen nennen und die Entscheidung benennen, die
  bei Gunnar liegt („Kündigung bis 30.09. möglich – Entscheidung: kündigen oder behalten“).
- Bankdaten an Webdienste schicken.
