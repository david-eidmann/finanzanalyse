# Papierkram

Gunnars privates Langzeit-Repo für allen Papierkram: Post und Dokumente, Akten und Verträge, Kontoumsätze
und Auswertungen. Ziel: kein Papier geht verloren, keine Frist wird verpasst, unnötige oder unnötig teure
Ausgaben fallen auf. Das Kommando heißt `papierkram`; `finanz` ist ein gleichwertiger Alias.
Gunnar führt keine Ablage; Agenten erledigen die Routine über Skills und melden sich kurz.

**Harte Regel:** Kontodaten, Kontoauszüge, Datenbank, Mails und Schlüssel werden nie committet.
Sie liegen in `daten/` (gitignored), ebenso alle Dokumente (`daten/dokumente/`). Committet werden nur Code,
Doku, Regeln und die Akten (`akte.toml`, Notizen).

## Aufbau

| Ordner | Inhalt |
|---|---|
| `akten/` | committet: eine Akte je Vertrag oder Thema (`akte.toml` und Notizen, keine Dokumente) |
| `inbox/` | gitignored: Gunnars schneller Eingang für alles (`inbox/lokal/` für Vertrauliches, nie an die API); `papierkram eingang` sortiert ein |
| `daten/` | gitignored: `finanz.db`, `settings.toml`, `state.toml`, Log, `inbox/` (Eingang, `inbox/dokumente/` für Papiere), `bank/` (Rohdateien), `dokumente/` (Dokumentenarchiv), `karten/` (Karten für Personen und Konten, `unterschriften/` nur für `rolle = ich`), `mail_entwuerfe/` (Entwurfsbuch von `mail entwurf`), `scan/` (Scan-Stapel: Rohstapel, Seitenspeicher, Plan, Prüfseite), `backups/`, Mail-Index |
| `regeln/` | committet: Kategorien und Zuordnungsregeln (`kategorien.toml`, `regeln.toml`), Schlagwort-Katalog (`tags.toml`), Quellen-Regeln des Archivs (`archivquellen.toml`) |
| `src/papierkram/` | Code, ein Unterpaket je Modul (banking, depot, documents, ui, analysis, backup, mail, …) |
| `tests/` | `unittest`, nur erfundene Daten |
| `docs/` | Doku je Modul, verbindlich: `architecture.md` |
| `.claude/skills/` | Agenten-Skills |

## Einrichten (neuer Rechner)

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\papierkram init --cloud-dir "G:\My Drive\backups\finanzanalyse"
.venv\Scripts\papierkram --help
```

Gibt es schon Sicherungen, legt `init` keine leere Datenbank an, sondern zeigt den Weg zurück: Schlüssel
aus dem Passwortmanager mit `papierkram backup key import` übernehmen, dann `papierkram backup restore`. Ganz neu:
`papierkram backup key create` (Schlüssel sofort in den Passwortmanager). Einzelheiten: `docs/backup.md`.
`settings.toml` bearbeitet nur Gunnar.

### Umstellung einer bestehenden Installation (früher Paket `finanzanalyse`)

Einmal im Repo-Wurzelverzeichnis (PowerShell), danach gehen `papierkram` und der Alias `finanz`:

```powershell
.venv\Scripts\python -m pip uninstall -y finanzanalyse; .venv\Scripts\python -m pip install -e .
```

Vorher startet der Alias `.venv\Scripts\finanz` nicht (er sucht das alte Paket), `.venv\Scripts\python -m papierkram …` geht schon.
Daten bleiben, wie sie sind (`finanz.db`, Sicherungen, Cloud-Ordner, Schlüssel); das Log heißt ab jetzt
`papierkram.log` (die alte Logdatei bleibt liegen), `FINANZ_DATA_DIR` gilt weiter, wenn
`PAPIERKRAM_DATA_DIR` nicht gesetzt ist.

## Skills (Claude Code)

- `/kontoauszuege` – Konten prüfen: neue Bankdateien importieren, Abdeckung, Saldenabgleich, offene
  Fälle, Kategorien, wiederkehrende Zahlungen, Auffälligkeiten, Fristen, Sicherung, Kurzbericht.
- `/mails` – Finanzpost in Thunderbird: Dokumente, Fristen, Preiserhöhungen.
- `/dokumente` – neue Post und Unterlagen: Eingang ablegen, offene Fristen, Akten zuordnen, Papiere suchen.
- `/steuererklaerungs-dokumente` – Steuermappe eines Jahres: Nachweise, Zusammenfassung, Kurzfassung für den
  Steuerberater, beide HTML-Seiten (Generator `scripts/build_html.py` im Skill-Ordner).

## Der Eingang für alles

Gunnar wirft alles in `inbox/` im Repo-Ordner (Kontoauszüge, Bankexporte, Post, Scans; Vertrauliches nach `inbox/lokal/`, das nie an die
API geht). Dann `papierkram eingang --dry-run` (zeigt je Datei den Weg: Bankimport, ins Archiv über die API mit Kostenschätzung, ins Archiv ohne API,
schon im Archiv, wartet, bleibt liegen mit Grund; nichts wird importiert, verschoben oder gesendet) und, wenn es passt, `papierkram eingang`.
Bankdateien werden importiert, alles andere läuft durch den Eingang des Dokumentenarchivs (`docs/archiv.md`, „Der Eingang für alles“);
Rohe Scanner-Einzüge lässt `eingang` für `scan lauf` liegen (`docs/scan.md`); dieselbe Routine nimmt auch Dateien direkt in `daten/inbox/` und `daten/inbox/dokumente/` mit. Einstellung `[eingang] ordner` (`docs/archiv.md`).

## Scan-Stapel

Rohe Scanner-Einzüge (Seiten ohne Textebene, durcheinander, Trennzettel zwischen den Haufen) legt `papierkram eingang` nicht ab, sondern lässt sie für
`papierkram scan lauf` liegen. Der Lauf kopiert sie unverändert nach `daten/scan/roh/`, erkennt leere und gedrehte Seiten lokal, lässt jede Seite einmal
von der API lesen, ordnet die Seiten zu Dokumenten, legt diese über den Eingang des Archivs ab und trägt als Bereich den Trennzettel des Haufens ein; jede
Seite hat am Ende genau einen Verbleib. Zuerst `scan lauf --dry-run` (Kostenschätzung), danach die Prüfseite `daten/scan/pruefung.html` (dort lässt sich jede Seite markieren; „Anmerkungen speichern“ lädt eine Datei herunter, die der Agent mit `scan anmerkungen einlesen` übernimmt). Einzelheiten und Korrekturen: `docs/scan.md`.

## Dokumente

Gunnar führt keine Ablage: Er legt eine Datei (PDF, Foto, Scan) in `daten/inbox/dokumente/` (Vertrauliches
in `daten/inbox/dokumente/lokal/`, das nie an die API geht). Dann `papierkram dokumente intake`: Die Claude-API
schreibt jede Datei einmal ab, vergibt Titel, Absender und Schlagwörter und beurteilt, ob etwas zu tun ist;
Original und Abschrift liegen danach in `daten/dokumente/`. Word, Excel, PowerPoint, OpenDocument, CSV, HTML, XML,
Kalender- und Wallet-Dateien liest ein Programm lokal (die API sieht nur den Text und füllt den Kopf, rund 0,03 bis
0,08 USD je Datei), ein ZIP-Archiv wird entpackt und jedes Mitglied einzeln abgelegt; Tabellen, die nach Kontoumsätzen
aussehen, werden abgelehnt. Code, Konfiguration, Signaturen u. Ä. bleiben bewusst draußen (kein Fehler), andere Typen (RTF,
TIFF, Mail-Dateien …) stehen mit Hinweis auf der Liste „nicht aufgenommen“ (`docs/archiv.md`, Abschnitt „Andere
Dateitypen“; die Typentabelle ist `documents/filetypes/file_types.py`). `papierkram dokumente fristen` zeigt, was offen ist.
Ansehen im Browser: `papierkram ui` (oder `unterlagen.cmd`, Verknüpfung mit `papierkram ui --verknuepfung`) startet die lokale,
nur lesende Seite „Unterlagen“: Übersicht, Suche mit Filtern, Dokument mit Abschrift und Original, Fristen, mögliche
Dubletten (`docs/ui.md`).
Ein API-Aufruf kostet Geld (rund 0,02 USD je Seite) und braucht den Schlüssel `CLAUDE_API_KEY` in `.env`;
mit `--dry-run` sieht man vorher, was ginge (Seiten, geschätzte Kosten; nichts wird gesendet oder abgelegt), jeder Lauf hat einen Kostendeckel (10 USD, mehr nur mit `--budget USD`).
Auch Ordnerbäume (`intake <ordner>`), Mail-Anhänge (`dokumente mails`) und der Mail-Schriftwechsel selbst (`dokumente mailtexte`, ein Dokument je Gespräch) laufen so ins Archiv; Kontoauszüge
gehen nie an die API, dasselbe Papier in zwei Dateien wird als Fassung gezeigt (`dokumente dubletten`; verknüpft wird nur von Hand).
Was ein Lauf prüfte und nicht ablegte (gescheitert oder bewusst ausgelassen), steht mit Grund auf der Liste „nicht aufgenommen“
(die wenigen Ausnahmen ohne Zeile, etwa nicht ausgewählte Mailtexte, nennt `docs/archiv.md`, Abschnitt „Nicht aufgenommen“; `dokumente nicht-aufgenommen`, in `papierkram ui` als Ansicht „Nicht aufgenommen“; was nie eine Unterlage ist, steht als
`keine_unterlage` ohne Handlungsbedarf darauf); ein Inhalt, für den schon bezahlt wurde und der
scheiterte, wird nicht von selbst noch einmal gesendet (`--nochmal`). Der Endpunkt ist fest `https://api.anthropic.com`; nur die
optionale Einstellung `[dokumente] api_url` ändert ihn. Fristen, die schon mehr als 90 Tage vor dem Eingang
abgelaufen waren (altes Papier), gelten als „bei Eingang verstrichen“: nicht offen, nur in
`dokumente fristen --alle`. Einzelheiten: `docs/archiv.md`.

## Kommandos

`papierkram <kommando> --help` zeigt die Optionen. Global: `--data-dir PFAD` (sonst `daten/` bzw.
`PAPIERKRAM_DATA_DIR`, früher `FINANZ_DATA_DIR`), `-v`.

| Modul | Kommando | Zweck |
|---|---|---|
| Start | `init` | Datenverzeichnis, Einstellungen und Datenbank anlegen |
| Eingang | `eingang` | alles aus `inbox/` einsortieren: Bankdateien importieren, Dokumente ins Archiv (`--dry-run` zuerst; dazu `--lokal`, `--budget`, `--limit`, `--parallel`, `--modell`, `--nochmal`, `--ausfuehrlich`, `--json` wie bei `dokumente intake`; ohne `--akte`, `--tag`, `--ohne`, `--mit-beipack`) |
| Banking | `import` | Bankdateien importieren und ablegen (Dateien oder `--inbox`) |
| | `status` | Konten, abgedeckte Zeiträume, Lücken, Saldenabgleich, geschlossene Konten, Hinweis bei langer Stille |
| | `konto schliessen` | ein Konto ist geschlossen: `<Kontonummer oder IBAN> --am DATUM [--bank BANK] [--json]` |
| | `konto oeffnen` | Schließung zurücknehmen: `<Kontonummer oder IBAN> [--bank BANK] [--json]` |
| | `booking cases` | gemeldete Buchungen mit Belegen auflisten |
| | `booking confirm` | Buchung ist echt (eine Id) bzw. zwei verschiedene Zahlungen (zwei Ids) |
| | `booking merge` | zwei Buchungen sind dieselbe Zahlung: zusammenführen |
| | `booking derive` | abgeleitete Tabellen neu berechnen (Darlehensraten, Umbuchungen, Entscheidungen) |
| Depot | `depot import` | Depotübersicht (Consorsbank, Export „Kompakt“) importieren |
| | `depot status` | Positionen, Werte und Entwicklung des letzten Depotstands |
| Analyse | `categorize` | Buchungen Kategorien zuordnen (`--explain`, `--set`, `--unset`, `--unclear`) |
| | `recurring` | wiederkehrende Zahlungen: Intervall, Betrag, Jahreskosten, Preisstufen |
| | `findings` | Auffälligkeiten nach Jahreswirkung; Belege, Entscheidung festhalten |
| | `report` | Berichte erzeugen (`--json`, `--stichtag`) |
| | `report --kategorie NAME` | Bericht zu einer Oberkategorie (z. B. Lebensmittel): pro Monat nach Unterkategorie, pro Jahr, letzte 12 Monate gegen die 12 davor, Gegenparteien, größte Buchungen, was nicht enthalten ist; HTML in `daten/reports/kategorie_<name>_<datum>.html`, `--json`, `--stichtag` |
| Dokumente | `dokumente intake` | Eingang `inbox/dokumente/`, Dateien oder Ordnerbäume transkribieren (PDF, Bild, `.txt`) oder lokal lesen (Office, Tabellen, HTML …, ZIP wird entpackt; die API füllt dort nur den Kopf) und ins Archiv ablegen (`--dry-run`, `--lokal`, `--akte`, `--tag`, `--limit`, `--budget` (Standard 10 USD), `--parallel`, `--ohne`, `--nochmal`) |
| | `dokumente mails` | Dokument-Anhänge ausgewählter Mails ins Archiv (Filter wie `mail search`, `--ids`, `--dry-run` zuerst, `--budget` (Standard 10 USD), `--ohne-absender`, `--ohne-anhang` / `--nur-anhang` (Anhangnamen-Muster, nie beide; ein ZIP wird nur nach seinem eigenen Namen beurteilt), `--nochmal`; Mails von oder an `[mail] ohne_adresse` (gemeinsame Postfächer) nie, auch nicht mit `--lokal`; Mails nur in Ordnern ohne Post (`[mail] ohne_ordner`: Entwürfe, Vorlagen, Postausgang) nie; AGB/Widerruf/Datenschutz-Beipack bleibt draußen, `--mit-beipack` nimmt es) |
| | `dokumente mailtexte` | der Schriftwechsel selbst (der Text der Mails, gewählt nach `regeln/mailtexte.toml`) als Dokumente: ein Gespräch = eine `.mailtext`-Datei, lokal gelesen, nur der Kopf über die API; `--dry-run` zuerst (eine Zeile je Gespräch mit Kosten), `--limit N` als Probe (die N neuesten; der Rest steht im echten Lauf als `nicht_versucht` auf der Liste), `--nicht-ausgewaehlt [--grund CODE]` zeigt die nicht ausgewählten Mails einzeln (Standard `keine_regel`, nur lesend), `--budget`, `--ohne-id` / `--ohne-betreff` / `--ohne-absender` / `--ohne-konto` halten Gespräche zurück (nie an die API), `--nur-zurueckgehaltene --lokal` legt sie nur lokal ab (nie ein Gespräch mit Mail eines gemeinsamen Postfachs); Mails nur in Ordnern ohne Post (`[mail] ohne_ordner`: Entwürfe, Vorlagen, Postausgang) weder als Saat noch als Begleitmail; Gunnars eigene Mail an eine Finanz-Domain (Versicherer, Bank …) gilt als Finanzmail, `an:` in der Korrespondentenliste nimmt alles, was er an diese Gegenseite schreibt; `--namen-nachholen` holt lokal abgelegte Gespräche mit privatem Namen pseudonymisiert nach (nur mit `[pseudonym] familiengespraeche_zur_api`); Namen aus `[privat] nur_lokal` in Gunnars `settings.toml` (Gespräche lokal oder nach Einordnung über Betreff, Beteiligte, getroffene Vornamen, Familienname und kleine Ausschnitte, `--ohne-inhalt MUSTER`, `--nur-einordnen`, `--dry-run` zeigt „offen“) halten Gespräche im selben Lauf lokal; Dateinamen mit solchen Namen gehen in `intake` und `dokumente mails` ebenfalls nur lokal; ein mit `dokumente entfernen` entferntes Gespräch kommt nie wieder |
| | `dokumente nicht-aufgenommen` | was ein Lauf ansah und nicht ablegte: Liste „nicht aufgenommen“ (`--art gescheitert\|ausgelassen`, `--grund` u. a. `dateityp`, `keine_unterlage`, `bankunterlage`, `--quelle`, `--json`) |
| | `dokumente dubletten` | dasselbe Papier in zwei Dateien: Fassungen zeigen, `suchen` (listet nur), `verknuepfen` (von Hand), `trennen` |
| | `dokumente transkribieren` | ein Dokument neu transkribieren (`--modell`, `--alles`; bei lokal gelesenen Typen nur den Kopf neu); Handänderungen bleiben |
| | `dokumente uebernehmen` | alte `akten/**/dokumente/` einmalig ins Archiv übernehmen (`--budget` (Standard 10 USD), `--parallel`, `--nochmal`, `--dry-run`) |
| | `dokumente einstufen` | Wichtigkeit (1 bis 10) und Kategorie (`regeln/einstufung.toml`) für archivierte Dokumente: ein kleiner pseudonymisierter Textaufruf je Dokument (kostet Geld, `--dry-run` zuerst, `--budget` (Standard 10 USD), `--parallel`, `--limit`, `--nochmal`, `--modell`, `--tag`, `--seit`, `--bis`), Dokumente ohne API nach Schätztabelle; Handgesetztes bleibt |
| | `dokumente einstufung` | Einstufung eines Dokuments zeigen oder von Hand setzen (`--wichtigkeit`, `--kategorie`, `--weg`) |
| | `dokumente liste` | Dokumente auflisten (`--tag`, `--akte`, `--offen`, `--mit-fassungen`, `--wichtig-ab`, `--kategorie`, `--nach-wichtigkeit`) |
| | `dokumente zeige` | ein Dokument mit allen Angaben (`--text`: Abschrift) |
| | `dokumente suche` | Schlagwort- und Volltextsuche (`--mit-fassungen`, `--wichtig-ab`, `--kategorie`, `--nach-wichtigkeit`) |
| | `dokumente fristen` | offene Fristen, Zahlungen und Handlungsbedarf (`--alle`: auch erledigt, bezahlt, bei Eingang verstrichen) |
| | `dokumente bereich` | Bereich (Trennzettel-Kürzel und Text) eines Dokuments zeigen, von Hand setzen, als offen markieren (`--offen`) oder entfernen (`--kein`); `dokumente liste` und `suche` filtern mit `--bereich KÜRZEL` und `--bereich-offen` |
| | `dokumente tag` | Schlagwörter setzen oder entfernen (`add`, `remove`; `erledigt`, `bezahlt`) |
| | `dokumente tags` | alle Schlagwörter; `umbenennen <alt> <neu>` führt zusammen |
| | `dokumente akte` | Dokument einer Akte zuordnen oder lösen (`--entfernen`) |
| | `dokumente reindex` | Dokumentenindex aus den Begleitdateien neu aufbauen |
| | `dokumente entfernen` | Dokumente wieder aus dem Archiv nehmen: Auswahl per id/Dateiname oder `--mail-adresse` (nur Dokumente, deren jede Herkunft eine Mail an/von der Adresse ist); ohne `--ja` nur Vorschau, mit `--ja --grund TEXT` entfernt und im Vermerk `entfernt.toml` festgehalten, der Eingang nimmt sie nicht wieder; `--liste`, `--wiederzulassen <id>` |
| | `dokumente ausschliessen` | Quellen der Liste „nicht aufgenommen“, die nie ins Archiv sollen (z. B. Phishing-Anhänge), für immer ausschließen: Auswahl per `eintrag` (oder `id`) aus `nicht-aufgenommen`, ohne `--ja` nur Vorschau, mit `--ja --grund TEXT` im Vermerk `ausgeschlossen.toml` festgehalten; kein Lauf öffnet, entpackt oder sendet sie mehr (Grund `ausgeschlossen`, kein Fehler, auch nicht mit `--nochmal`); `--liste`, `--wiederzulassen <eintrag>` |
| Scan-Stapel | `scan lauf` | rohe Scanner-Einzüge aus dem Eingang zu einzelnen Dokumenten: aufnehmen, Seiten lesen, ordnen, ablegen, Bereich eintragen (`--dry-run` zuerst; `--bis seiten\|gruppen`, `--budget` (Standard 10 USD), `--parallel`, `--modell` (Köpfe), `--gruendlich`, `--lokal`, `--batch` (Lesen, Ordnen und Köpfe über die Batch-API zum Batch-Preis, Ergebnis später in typisch 5-10 Runden; derselbe Befehl holt ab), `--warten`, `--json`; ohne Pfade der Eingang, sonst werden die Dateien kopiert) |
| | `scan stand` | Seitenbilanz: Stapel, Seiten je Klasse, Kosten, offene Bereiche, fehlende und unklare Seiten; schreibt die Prüfseite neu (`--json`); holt offene Batches immer ab (sendet nichts Neues, kostet nichts); `--batch-verwerfen B3 [--ja]` verwirft einen Batch (ohne `--ja` Vorschau) |
| | `scan trennen`, `scan verbinden`, `scan seite`, `scan trenner` | Korrekturen am Plan: neues Dokument ab Seite, Dokumente verbinden, Seite verschieben/leer/Inhalt/drehen, Trennzettel umbenennen (`docs/scan.md`) |
| | `scan anmerkungen einlesen`, `liste`, `plan`, `anwenden`, `erledigt` | Markierungen von der Prüfseite: die heruntergeladene Datei `scan_anmerkungen_<datum>_<zeit>.json` einlesen (`--dry-run`), als Arbeitsliste zeigen (`--offen`/`--alle`, `--json`), in Korrekturschritte übersetzen (Vorschau), mechanische ausführen (`--nur A3 …`, `--ja`), von Hand abhaken (`--verworfen`, `--notiz`); kein API-Aufruf (`docs/scan.md`, „Markieren auf der Prüfseite“) |
| Unterlagen | `ui` | lokale, nur lesende Webseite über das Dokumentenarchiv (`--port`, `--kein-browser`, `--verknuepfung` legt eine Desktop-Verknüpfung an, `--verknuepfung-ordner`) |
| Karten | `karten liste` | alle Karten für Personen und Konten (`--art person\|konto`, `--json`; `docs/karten.md`) |
| | `karten zeigen` | eine Karte ganz oder ein Wert in Formularschreibweise: `KUERZEL --feld FELD [--format …]` (Datum `iso\|tt.mm.jjjj\|ttmmjjjj`, IBAN `kompakt\|gruppen\|maskiert`, abgeleitet `name`, `name_voll`, `name_komma`, `strasse_nr`, `land_kurz`, `anschrift_zeile`, `anschrift`, `inhaber_namen`), `--json`; statt des Kürzels geht die Rolle einer Person (`vater`) |
| | `karten neu` | Karte anlegen: `person\|konto KUERZEL feld=wert …` (Listen mit Komma, unbekannte Felder bleiben als Zusatzfelder) |
| | `karten setzen` | Felder ändern: `KUERZEL feld=wert …`, `feld=` löscht |
| | `karten entfernen` | Karte löschen (ohne `--ja` nur Vorschau; nie eine Person, die noch Inhaber eines Kontos ist) |
| | `karten konten-abgleich` | Kontokarten aus der Datenbank anlegen und nachführen (IBAN, frühere IBANs, Kontonummer, BLZ; Handgesetztes bleibt; `--dry-run`, `--json`) |
| | `karten suche` | welche Personen und Konten kommen in einem Text vor (`TEXT …` oder `--datei PFAD`, `--json`; Stärke stark/schwach) |
| | `karten umbenennen` | `ALT NEU`: neues Kürzel; `inhaber`-Verweise und Unterschriften ziehen mit (`--dry-run`) |
| | `karten formular felder` | Felder eines PDF-Formulars (Art, Wert, Höchstlänge, Zustände, Seite, Rechteck) und die passende Vorlage (`--json`) |
| | `karten formular fuellen` | `PDF --nach ZIEL.pdf [ROLLE=kuerzel …] [FELD=wert …]`: Formular aus den Karten füllen, Vorlagen `regeln/formulare/` (`--vorlage`, `--datum`, `--dry-run`, `--ersetzen`, `--json`); `--unterschrift` (nur auf Gunnars Wort; `--stift`, `--unterschrift-nr`, `--unterschrift-bei`) |
| | `karten unterschrift blatt` | gescanntes Blatt in einzelne Unterschriften zerlegen (`--seite`, `--drehen`, `--stift`, `--dry-run`, `--json`); nur `rolle = ich` |
| | `karten unterschrift setzen` | eine Unterschrift aus `--bild` oder `--aus-pdf … --seite N --bereich x0,y0,x1,y1` hinzufügen |
| | `karten unterschrift liste`, `zeigen`, `stift`, `entfernen` | Varianten auflisten, Maße und Pfad (`--uebersicht ZIEL.png`: Kontaktbogen), Stift setzen (`--sicher`), entfernen (`--nr`, ohne `--ja` Vorschau) |
| Akten | `akten add` | Datei ins Archiv aufnehmen und einer Akte zuordnen (wie `dokumente intake`, mit Akte) |
| | `akten list` | Akten mit Fristen, Beitrag und Dokumentzahl auflisten (`--json`: `nicht_uebernommen` = Dateien im alten Ordner, noch nicht im Archiv) |
| | `akten missing` | Fehlliste: welche Unterlagen fehlen, wozu, wo sie vermutlich liegen |
| | `akten new` | neue Akte anlegen (`akte.toml` und `notizen.md`) |
| | `akten sync` | Akten (`akte.toml`) indexieren, Dokumentenarchiv auffrischen, Probleme zeigen |
| Sicherung | `backup run` | Sicherung jetzt erstellen (lokal und verschlüsselt in die Cloud) |
| | `backup verify` | neueste Sicherungen probeweise entschlüsseln und prüfen |
| | `backup restore` | Datenbank aus einer Sicherung zurückholen (`--source`, `--date`, `--file`; `--settings` Einstellungen, `--bank` Bankdateien) |
| | `backup restore --dokumente` | fehlende Dateien des Dokumentenarchivs (Originale und Begleitdateien) aus der Cloud zurückholen; Vorhandenes bleibt |
| | `backup restore --karten` | fehlende Karten (Personen, Konten) aus der Cloud zurückholen; Vorhandenes bleibt |
| | `backup restore --mail-entwuerfe` | fehlende Dateien des Entwurfsbuchs (`mail_entwuerfe/`) aus der Cloud zurückholen; Vorhandenes bleibt |
| | `backup key create` | neuen Sicherungsschlüssel erzeugen und einmal anzeigen |
| | `backup key show` | Sicherungsschlüssel anzeigen (für den Passwortmanager) |
| | `backup key import` | Sicherungsschlüssel aus dem Passwortmanager übernehmen |
| Mail | `mail index` | Thunderbird-Postfächer indexieren |
| | `mail search` | Mails durchsuchen |
| | `mail show` | eine Mail lesbar anzeigen |
| | `mail extract` | Mails und Anhänge nach `inbox/mail/<ID>/` schreiben |
| | `mail checked` | Mails als geprüft vermerken |
| | `mail status` | Umfang des Mail-Index je Konto |
| | `mail entwurf speichern` | Mailentwurf über Thunderbirds Verfassen-Fenster in den Entwurfsordner speichern (nie gesendet) und ins Entwurfsbuch `mail_entwuerfe/` eintragen; `--dry-run` zuerst, `--trotzdem` wenn Gunnar den letzten Entwurf zum Betreff bearbeitet hat; danach (auch bei `--dry-run`) die Entwürfe im Entwurfsordner, die älter als `[mail] old_draft_days` (60) Tage sind |
| | `mail entwurf stand` | Zustand eines Entwurfs (unverändert, von Gunnar bearbeitet, gesendet, nicht gefunden), nur die geänderten Sätze |
| | `mail entwurf liste` | das Entwurfsbuch mit dem Zustand der letzten Prüfung, danach die alten Entwürfe in den Entwurfsordnern seiner Konten (`--json`: Felder `entwuerfe`, `alte_entwuerfe`, `alte_ab_tagen`) |

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

## Doku

`docs/architecture.md` (verbindlich), `docs/modules.md` (neues Modul, Kommando, Migration, Tests),
`docs/data_model.md`, `docs/banking.md`, `docs/depot.md`, `docs/archiv.md`, `docs/akten.md`, `docs/ui.md`, `docs/analysis.md`,
`docs/mail.md`, `docs/backup.md`, `docs/automation.md`, `docs/scan.md`.
Zum Ansehen: `docs/ablauf.html` (Doppelklick, läuft ohne Netz) zeigt den Weg eines eingehenden Dokuments als Bild mit Beispielen.
