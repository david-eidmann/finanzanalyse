---
name: mails
description: >-
  Gunnars Finanzpost in Thunderbird prüfen: Mail-Index auffrischen, finanzrelevante Mails seit
  der letzten Prüfung auflisten, nach Absender/Vertrag gruppieren, wichtige Anhänge nach
  daten/inbox/mail/ ziehen, Fristen und Preiserhöhungen markieren, kurzer Bericht mit wenigen
  konkreten Fragen. Trigger: "/mails", "neue Finanzpost", "check meine Mails",
  "Beitragsanpassung gekommen?", "welche Fristen laufen".
---

# mails

Alles läuft über die CLI `papierkram` (Alias `finanz`) im Repo `C:\data\privat\code\finanzanalyse`
(`.venv\Scripts\papierkram …`). Doku: `docs/mail.md`. Thunderbird wird nur gelesen, nie beschrieben – einzige
Ausnahme sind Entwürfe, die Thunderbird selbst über sein Verfassen-Fenster speichert (Abschnitt „Entwürfe“);
`akten/` fasst dieser Skill nicht an (Ablegen ins Dokumentenarchiv: `papierkram dokumente intake`, Skill
`/dokumente`, eigener Schritt).

## Ablauf

1. **Index auffrischen:** `papierkram mail index --quiet`. Erster Lauf ~6 min, danach Sekunden.
   Meldet er unlesbare Mails, nur die Zahl berichten.
2. **Kandidaten holen:** `papierkram mail search --finance --new --json --limit 300`.
   Fehler „Noch keine Prüfung vermerkt“ → erster Lauf: `--since` = heute minus 90 Tage statt
   `--new`. Bei mehr als 150 Treffern zuerst `--level hoch`, den Rest nur zählen.
3. **Sichten:** Offensichtliches Rauschen (Werbung, Newsletter, Versandbestätigungen ohne Betrag)
   anhand Betreff/Absender/Grund verwerfen. Für den Rest `papierkram mail show <ID> --max-chars 4000`
   lesen – nur so viel, wie für Anbieter, Vertragsnummer, Betrag, Datum nötig.
4. **Gruppieren** nach Anbieter/Vertrag (Absender-Domain + Vertrags-/Versicherungsnummer im Text,
   z. B. Generali Kfz „DA-X 1818“). Bekannte Akten: `akten/<bereich>/<akte>/akte.toml`, falls
   vorhanden, sonst die Ordner unter `versicherung/` usw.
5. **Anhänge sichern**, die aufzuheben sind (Police, Nachtrag, Beitragsrechnung, Jahresabrechnung,
   Steuerbescheid, Vertragsbestätigung, Kündigungsbestätigung – keine Werbe-PDFs, AGB nur wenn
   neu): `papierkram mail extract <ID>… --attachments --type pdf`. Ziel
   `daten/inbox/mail/<ID>/` mit `.json` daneben; `papierkram dokumente intake daten/inbox/mail/<ID>/<Datei>`
   (Skill `/dokumente`) legt sie ins Archiv.
   **Ablegen anbieten:** Nach der Liste der wichtigen Mails bietet die Routine an, deren Anhänge ins Archiv zu
   legen, und zeigt die Vorschau: `papierkram dokumente mails --ids <ID…> --dry-run` (Anhänge, Seiten, geschätzte
   Kosten (lange PDFs laufen in mehreren Aufrufen und sind teurer: die Schätzung „in N Aufrufen“ nennen; Office-Dateien, Tabellen, HTML und
   ZIP-Mitglieder erscheinen als „lokal gelesen, nur der Kopf über die API“, je Datei ein kurzer Aufruf; gewählt werden Mails mit mindestens
   einem gewollten oder nicht unterstützten Anhang, nicht nur mit PDF); nichts wird gesendet oder abgelegt, nur die Liste „nicht aufgenommen“ wird aufgefrischt; Exit-Code 1
   heißt dort: einige Anhänge würden scheitern). Der echte Lauf
   (`papierkram dokumente mails --ids <ID…>`, gedeckelt auf 10 USD, mehr nur mit `--budget USD` auf Gunnars Betrag)
   **nur auf Gunnars Wort**: er kostet API-Geld und schickt die Dokumente an die Claude-API. Danach
   `papierkram dokumente nicht-aufgenommen`: die gescheiterten Anhänge (Grund, was Gunnar tun kann; Näheres im Skill
   `/dokumente`) einzeln nennen (`dateityp`: der Text nennt, wie der Anhang hineinkommt; `bankunterlage`: nur Gunnar entscheidet über `--lokal`), die
ausgelassenen (Beipack, Absender, Bilder, `keine_unterlage` wie Signaturen und Logos: nichts zu tun) nur als Zahlen. Ein schon bezahlt
   gescheiterter Anhang wird nicht von selbst erneut gesendet; `--nochmal` kostet wieder Geld und nur auf Gunnars
   Anweisung. Zwischenablage
   `daten/inbox/mail/_archivlauf/` und die Laufsperre `daten/archivlauf.lock` fasst die Routine nicht an; Firmenabsender, die nie in Frage kommen, wären ein
   Vorschlag für `regeln/archivquellen.toml` (nicht ungefragt ändern).
5b. **Mail-Texte** (der Schriftwechsel selbst, nach den Anhängen): **vorher** einmal Gunnar nach den Namen fragen, die nie an
   die API sollen (Vornamen der Familienmitglieder, Familienname), und die Zeilen für seine `settings.toml` **vorschlagen**
   (Agenten tragen sie nicht ein; Beispiel mit erfundenen Namen: `[privat]`, `nur_lokal = ["Tilda"]`, `familienname = "Beispielmann"`;
   fehlt der Abschnitt, gibt es keinen Schutz durch Namen). Dann `papierkram dokumente mailtexte --dry-run` (zeigt „nur lokal wegen
   Name“ in vier Gruppen, darunter `ungeprueft`: bei der Namensprüfung nicht lesbar, fail closed lokal; Unklare als „offen“ mit Schätzung, kein Aufruf), bei Unklaren optional `--nur-einordnen` (nur die
   Einordnungsaufrufe, nichts abgelegt; Betreff, Beteiligte, getroffene Vornamen, Familienname und die Ausschnitte um den Namen gehen dafür an die API, nur auf Gunnars Wort), erst dann der
   Lauf. Namen in Anhang-Dateinamen gelten schon bei `dokumente mails`/`intake`, Dokumentinhalte werden nicht geprüft. Auswahl nach
   `regeln/mailtexte.toml`, ein Gespräch = ein Dokument). Ansehen: was **zurückgehalten** wird (Lohn, Steuerbescheid, Ausweis,
   Gesundheit …: nie an die API; Griffe `--ohne-id`/`--ohne-betreff`/`--ohne-absender`/`--ohne-konto` oder `[zurueckhalten]` nur
   vorschlagen), was gesendet würde (Zeilen je Gespräch, Kostenzeile). Der echte Lauf (`papierkram dokumente mailtexte`, ein
   Rückstau mit `--limit 20` als Probe und `--budget USD` auf Gunnars Betrag) **nur auf Gunnars Wort**: er kostet API-Geld und
   schickt Mailtexte an die Claude-API. Zurückgehaltene Gespräche legt nur Gunnars Wort lokal ab
   (`--nur-zurueckgehaltene --lokal`, nichts wird gesendet; Gespräche mit Mails gemeinsamer Postfächer, Griff `adresse`, nie).
   Zurückgehaltene (auch „über den gleichen Betreff“ oder `adresse`), `entfernt` (von Gunnar entfernt, nie wieder) und
   `bankunterlage` (Kontoauszugs-Optik, geht nur mit `--lokal` und auf Gunnars Wort) sind keine Fehler, die man „behebt“;
   nur nennen. Ein Zurückhalten nach Mail-ID, das nichts trifft („hält in diesem Lauf nichts zurück“), Gunnar melden.
   **Nach jedem `mailtexte`-Lauf** `papierkram dokumente mailtexte --nicht-ausgewaehlt` ansehen (Grund `keine_regel`, neueste zuerst,
   am besten mit `--since <Datum der letzten Prüfung>`; nur lesend, kein API-Aufruf) und jede Mail, die wie ein echter Brief aussieht,
   Gunnar mit id, Datum, Absender und Betreff nennen. Nie von selbst eine Regel in `regeln/mailtexte.toml` eintragen und nie von
   selbst einen API-Befehl starten: nur vorschlagen (Anhänge: `dokumente mails --ids ID`; der Text braucht eine passende `[[art]]`).
   Doku: `docs/archiv.md`, „Mail-Texte als Dokumente“.
6. **Markieren:** Signal `preis` (Beitragsanpassung, Preiserhöhung) → alter und neuer Betrag, ab
   wann, Prozent. Signal `frist` oder Kündigungsrecht → Datum ausrechnen und nennen
   (Sonderkündigungsrecht meist 1 Monat ab Zugang der Mitteilung). Mahnungen und
   Rücklastschriften immer nach oben.
7. **Abschließen:** erst wenn der Bericht steht `papierkram mail checked`.

## Entwürfe

Mailentwürfe für Gunnar (an Versicherer, Ämter …; in Unterlagen für Dritte heißt er David Eidmann) gehen über
`papierkram mail entwurf speichern --konto <konto> --an <adresse> --betreff "<betreff>" --text <datei.txt>
[--anhang <pfad>]`: Thunderbird speichert sie in den Entwurfsordner, gesendet wird nie etwas, Gunnar sendet selbst.
Text als UTF-8-Datei im Scratchpad, nicht in `daten/`. Endet sie auf `.html`, wird es ein HTML-Entwurf (Listen,
Schrift wie in Gunnars HTML-Mails; verglichen wird der Text, den das HTML ergibt; das Logo der Signatur zählt nicht
als Anhang), sonst reiner Text.

- Erst `--dry-run` (Absender, Ordner, Anhänge prüfen). Vor dem echten Lauf Gunnar ankündigen, dass das
  Verfassen-Fenster kurz aufspringt und wieder schließt; das Fenster nicht anfassen, solange es läuft.
- **Vor jedem Überarbeiten** eines Entwurfs zuerst `papierkram mail entwurf stand [<nr>]`: `bearbeitet` heißt,
  Gunnar hat ihn geändert – seine geänderten Sätze übernehmen, dann neu speichern; `gesendet` heißt, er ist raus,
  nichts mehr überarbeiten. `speichern` verweigert einen neuen Entwurf zum selben Betreff, wenn der letzte bearbeitet
  ist; `--trotzdem` nur auf Gunnars Wort.
- `stand` zeigt nur geänderte Sätze, nie den ganzen Text; den ganzen Entwurf nicht von sich aus lesen.
- Meldet ein Fehler „Verfassen-Fenster ist offen geblieben“ oder „kann ich nicht sehen“, Gunnar das sagen; kein
  zweiter Versuch, solange ein Fenster mit dem Betreff offen ist. `papierkram mail entwurf liste` zeigt das Buch.
- **Alte Entwürfe:** Nach `speichern` (auch `--dry-run`) und in `liste` steht ein Block „Alte Entwürfe: …“ mit den
  Entwürfen, die länger als 60 Tage (`[mail] old_draft_days`) im Entwurfsordner liegen, auch Gunnars eigene (Datum,
  Empfänger, Betreff, bei Entwürfen aus dem Buch die Nummer). Steht er da, Gunnar die Zeilen im Bericht vorlegen und
  fragen, ob sie noch aktuell sind und ob er die nicht mehr aktuellen löscht – löschen kann nur er in Thunderbird,
  das Programm nie. Die Mailtexte dafür nicht lesen. Fehlt der Block, gibt es keine alten.
- Betreff ohne `"` und ohne die Folge `',`; keine Zeilenumbrüche im Betreff.

## Bericht an Gunnar (deutsch, knapp)

- Eine Zeile: Zeitraum, Zahl der Kandidaten, davon relevant.
- **Handeln** (nach Dringlichkeit): Fristen mit Datum, Preiserhöhungen mit Betrag alt → neu,
  Mahnungen.
- **Abgelegt:** welche Dateien unter `daten/inbox/mail/` liegen oder (nach Gunnars Ja) ins Archiv kamen
  (Anbieter, Dokumentart, Datum); sonst die Frage, ob die Anhänge abgelegt werden sollen (mit Seiten und
  geschätzten Kosten aus der Vorschau).
- **Nicht aufgenommen** (nach einem echten Lauf): gescheiterte Anhänge einzeln mit Grund, ausgelassene als Zahlen.
- **Zur Kenntnis:** übrige Gruppen je eine Zeile.
- Am Ende höchstens 3–5 konkrete Fragen („Soll ich den Kfz-Vertrag zum 26.12. kündigen?“,
  „Gehört Vertrag X noch zu dir?“) – keine allgemeinen.

## Regeln

- Mailinhalte bleiben auf diesem Rechner: nichts an Webdienste schicken, keine Weiterleitung.
  Im Bericht Anbieter und Domains nennen, keine fremden Mailadressen.
- Nichts löschen, nichts in Thunderbird (außer Entwürfen über `mail entwurf speichern`) oder `akten/` ändern. Die API-Transkription (`dokumente intake`,
  `dokumente mails`) schickt den Anhang an die Claude-API: nur auf Gunnars Anweisung, sonst `--lokal`.
- Zu viel Rauschen oder fehlende Treffer → Vorschlag für `src/papierkram/mail/finance_rules.toml`
  (Domain/Stichwort) in den Bericht, nicht ungefragt ändern.
