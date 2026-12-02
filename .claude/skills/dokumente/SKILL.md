---
name: dokumente
description: >-
  Gunnars neue Post und Unterlagen verarbeiten (Routine): Eingang daten/inbox/dokumente/ ansehen,
  Dokumente von der Claude-API abschreiben und ins Archiv ablegen lassen, je neuem Dokument sagen,
  was es ist und was Gunnar bis wann tun muss, offene Fristen zeigen, Akten zuordnen, Erledigtes
  abhaken, Papiere suchen, kurzer Bericht mit Kostenzeile. Trigger: "/dokumente", "neue Post",
  "neue Unterlagen", "Dokumente ablegen", "was muss ich tun", "welche Fristen laufen",
  "wo ist der Bescheid", "such mir das Schreiben".
---

# dokumente

Alles läuft über die CLI `papierkram` (Alias `finanz`) im Repo `C:\data\privat\code\finanzanalyse`
(`.venv\Scripts\papierkram …`; in Git Bash vorher `PYTHONIOENCODING=utf-8`). Doku: `docs/archiv.md`
(Archiv, Schlagwörter, Eingang, Suche, Fristen), `docs/akten.md`, `docs/backup.md`. Gunnar führt keine
Ablage: Er legt Dateien in `daten\inbox\dokumente\`, der Agent erledigt den Rest und fragt nur gezielt.
Mails mit Anhängen: Skill `/mails`; deren Anhänge legt `papierkram dokumente mails` ab (oder `intake` erkennt sie in
`daten\inbox\mail\<ID>\`). Gunnar kann auch einen Ordner nennen (`papierkram dokumente intake <ordner>`): der Baum
wird gelesen, nie verschoben oder geändert.
Den Mail-Schriftwechsel selbst (den Text der Mails, ein Gespräch = ein Dokument) legt `papierkram dokumente mailtexte` ab:
erst die Anhänge (`dokumente mails`), dann `dokumente mailtexte --dry-run`, ansehen, was zurückgehalten wird
(nie an die API) und was gesendet würde; ein echter Lauf nur auf Gunnars Wort (Geld, Mailtexte gehen an die API;
Probe mit `--limit 20`, `--budget USD` auf Gunnars Betrag), Zurückgehaltene nur auf sein Wort lokal
(`--nur-zurueckgehaltene --lokal`; nie Gespräche mit Mails gemeinsamer Postfächer, Griff `adresse`). Zurückgehaltene,
`entfernte` (von Gunnar entfernt, auch mit `--lokal` nie wieder; `--wiederzulassen <id>` nur auf sein Wort) und von der
Bankregel abgelehnte Gespräche (`bankunterlage`, nur mit `--lokal` und auf sein Wort) sind keine Fehler, die man behebt. Nach einem `mailtexte`-Lauf `dokumente mailtexte --nicht-ausgewaehlt` ansehen (Grund `keine_regel`, neueste zuerst, am besten `--since <letzte Prüfung>`, nur lesend) und jede Mail, die wie ein echter Brief aussieht, Gunnar mit id, Datum, Absender und Betreff nennen; nie selbst Regeln eintragen oder API-Befehle starten. Kommen solche Briefe wiederholt von derselben Gegenseite (Handwerker, Berater), die Zeile für seine Liste `[mailtexte] korrespondenten` in settings.toml vorschlagen (Adresse oder Domain, `!` für deren Newsletter, `von:` davor zählt nur als Absender – für Gunnars eigenes Postfach, Regel `korrespondent_privat_von`; Gunnar trägt sie ein) – dann nimmt `mailtexte` jede Mail mit ihr, egal welcher Betreff (Regel `korrespondent_privat` im Kopf und je Gespräch). Die Gruppe `ungeprueft` im Lauf („nur lokal, weil bei der Namensprüfung nicht lesbar“) heißt: lokal, nie an die API. Namen aus Gunnars `[privat] nur_lokal` (settings.toml, Agenten schlagen die Zeilen nur vor) im **Dateinamen** machen eine Datei im selben Lauf lokal (Gruppe „Nur lokal wegen Name“; der Inhalt wird nicht geprüft). Doku: `docs/archiv.md`, „Mail-Texte als Dokumente“, „Private Namen“.

## Ablauf

0. **Alles auf einmal:** die Routine beginnt mit `papierkram eingang --dry-run`: Gunnars schneller Eingang `inbox\` (Repo-Ordner,
   Vertrauliches in `inbox\lokal\`) plus `daten\inbox\` und `daten\inbox\dokumente\`; je Datei der Weg (Bankimport, Archiv mit
   API und Kostenschätzung, lokal, schon da, wartet, bleibt liegen mit Grund). Ein echtes `papierkram eingang` (ohne `--dry-run`,
   ohne `--lokal`) nur auf Gunnars Anweisung (kostet Geld, sendet an die API; importiert auch Bankdateien). Agenten dürfen Dateien
   in `inbox\` legen, nie daraus löschen. Doku: `docs/archiv.md`, „Der Eingang für alles“.
1. **Eingang ansehen:** `papierkram dokumente intake --dry-run` (mit einem Ordner: `intake <ordner> --dry-run`).
   Die Vorschau sendet nichts und legt nichts ab (sie frischt nur die Liste „nicht aufgenommen“ auf): Dateien, schon im Archiv, gleicher Text (kommt als Fassung ohne API), neu mit
   Seiten und geschätzten Kosten, was scheitern würde (dann Exit-Code 1 - kein Programmfehler, die Gründe
   stehen in der Vorschau), was als Kontoauszug abgelehnt würde, was „zu lang für einen Aufruf“ ist (nur noch Nichtteilbares: lange `.txt`, einzelne Seite), was „schon bezahlt und
   gescheitert“ ist (wird nicht erneut gesendet), welche PDFs in mehreren Aufrufen (Seitenbereichen) laufen und
   wo die Seitenzahl unbekannt ist („Kosten aus der Dateigröße geschätzt“), welche Dateien „lokal gelesen, nur der Kopf über die API“
   laufen (Word, Excel, CSV, HTML …, ZIP-Mitglieder einzeln: ein kurzer Aufruf je Datei, zusammen als „davon M lokal gelesen“ geschätzt; die Datei selbst geht nie
   an die API) und welche „bewusst ausgelassen (keine Unterlage)“ sind (kein Fehler, nichts zu tun), und welche Dateien „ohne Textschicht“ nicht auf
   Kontoauszug prüfbar sind (diese Gunnar nennen). Nennen, was
   wartet, wie viele Seiten insgesamt, welche Dateien an die API gingen und die geschätzten Kosten. Liegt nichts im Eingang, weiter mit Schritt 4. Fehlt der
   API-Schlüssel, sagt der Lauf, wohin er gehört (`.env`); den Schlüssel nie anzeigen.
2. **Ablegen:** nur wenn Gunnar die Routine gestartet hat (oder ausdrücklich darum bat), ohne `--dry-run`:
   `papierkram dokumente intake` (jeder Lauf ist auf 10 USD gedeckelt; mehr nur mit `--budget USD`, wenn Gunnar
   den Betrag genannt hat; `--parallel N` bleibt beim Standard 3). **Ein Ordnerbaum oder ein Rückstau nur
   nach Gunnars ausdrücklichem Ja zu genau dieser Vorschau** (Dateien, Seiten, Kosten, Budget).
   Meldet der Lauf „es läuft schon ein Archivlauf“, nicht die Sperrdatei löschen: Gunnar fragen.
   **Lange PDFs** (über 37 Seiten) laufen von selbst in mehreren Aufrufen (Seitenbereichen, eine Begleitdatei) und
   kosten mehr als eine einfache Seitenrechnung (jeder Aufruf liest das ganze PDF); vor dem echten Lauf die
   Schätzung der Vorschau („geschätzt X USD in N Aufrufen“) nennen. Wird ein langes Dokument zwischen zwei Aufrufen
   vom Budget angehalten, ist es bezahlt gescheitert (`budget`): Gunnar fragen, nur er entscheidet über `--nochmal`
   und ein höheres `--budget`.
   Stoppt das Budget, steht der Rest als „wartet (Budget)“ da: berichten und Gunnar fragen, nicht selbst
   erhöhen. Das ist ein echter API-Aufruf und
   kostet Geld; Gunnars Start der Routine gilt als Anweisung, ein bloßes Nachfragen nach dem Stand nicht.
   **Danach die Liste zeigen:** `papierkram dokumente nicht-aufgenommen` (die letzte Zeile des Laufs nennt die Zahlen).
   Die **gescheiterten** Quellen einzeln Gunnar nennen, mit Grund und dem, was er tun kann: `passwort` (Gunnar entfernt den Schutz
   und legt die Datei in den Eingang), `zu_lang` (eine Seite allein zu lang bzw. lange `.txt`: von Hand teilen oder `--lokal`), `zu_gross` (über 600 Seiten oder
   23,6 MB: teilen, verkleinern oder `--lokal`; lokal gelesene Typen und ZIP-Archive haben eigene Grenzen, der Text der Zeile nennt sie), `dateityp` (hier nicht gelesen: der Text der Zeile
   nennt, wie die Datei hineinkommt, meist als PDF speichern oder drucken), `nicht_lesbar` (Datei prüfen oder neu besorgen), `bankunterlage` (nur Gunnar entscheidet über
   `--lokal`; das gilt auch für eine Tabelle oder Office-Datei, die nach Kontoumsätzen aussieht), `api_fehler` (schon bezahlt, siehe Regeln), `nicht_versucht` (der nächste Lauf nimmt sie mit),
   `fehler` (Text nennen). Die **ausgelassenen** (Beipack, Absender, Bilder, Ordnermuster, `keine_unterlage`: Code,
   Konfiguration, Signaturen, dekorative HTML-Seiten; dafür ist nichts zu tun) nur als Zahlen je Grund;
   einzeln nur auf Wunsch (`--art ausgelassen`, `--grund <code>`).
3. **Je neues Dokument berichten:** Was es ist (Absender, Titel, Datum, Betrag), was Gunnar bis wann tun
   muss (`handlungsbedarf`, `frist`, `faellig`), welche Akte erkannt wurde. Details: `papierkram dokumente
   zeige <ref>` (`--text` nur, wenn die Abschrift gebraucht wird). Dubletten („schon da“) sind kein Fehler.
   Auch nennen: Dateien, die als **Fassung** (gleicher Text wie ein Archivdokument, ohne API) abgelegt wurden,
   und die sicheren und möglichen Dubletten aus dem Bericht (der Eingang verknüpft nie, er listet nur). Für mögliche Paare im ganzen Archiv:
   `papierkram dokumente dubletten` (Liste) oder `dubletten suchen` (ergänzt höchstens fehlende Textabdrücke,
   **verknüpft nichts**, listet sichere und mögliche Paare mit dem Befehl je Paar). Die Paare Gunnar vorlegen
   und erst auf sein Wort den Befehl der Liste ausführen: `verknuepfen <haupt> <fassung>` bzw. `trennen <a> <b>`;
   Fassungen zeigt `liste`/`suche` nur mit `--mit-fassungen`.
4. **Alles Offene:** `papierkram dokumente fristen` (nach Datum, Überfälliges zuerst nennen; `--alle` nur auf
   Wunsch). Die Fristen der Verträge liefert `papierkram akten list`.
5. **Akten zuordnen**, wo es eindeutig ist: `papierkram dokumente akte <ref> <bereich/akte>`. Gibt es für
   einen neuen Vertrag noch keine Akte: `papierkram akten new <bereich/akte> --titel …` anlegen und
   zuordnen. Im Zweifel Gunnar fragen, nicht raten.
6. **Abhaken**, was Gunnar als erledigt meldet: `papierkram dokumente tag add <ref> erledigt` (Frist und
   Handlungsbedarf erledigt) bzw. `bezahlt` (Zahlung geleistet). Nur auf sein Wort, nie aus eigener Annahme.
7. **Suchen**, wenn Gunnar ein Papier sucht: `papierkram dokumente suche <Wörter…> [--tag T]…`
   (`papierkram dokumente liste --tag T` zum Stöbern). Treffer mit Titel, Datum, Absender und Pfad nennen; die
   Suche nennt den Schritt, der getroffen hat. Nach Wichtigkeit und Lebensbereich: `--wichtig-ab N`, `--kategorie HAUPT[/UNTER]`,
   `--nach-wichtigkeit` (Zeilen enden mit ` W8`); Werte zeigt oder setzt `papierkram dokumente einstufung <ref>` (von Hand Gesetztes bleibt).
   Sind Dokumente noch nicht eingestuft (neue Ablagen mit API-Kopf haben die Werte schon), Gunnar `papierkram dokumente einstufen --dry-run`
   (nichts gesendet) zeigen und den echten Lauf anbieten; er kostet Geld und läuft nur auf sein Wort (Haiku grob 0,0004 USD je Dokument).
8. **Entfernen**, nur wenn Gunnar es für benannte Dokumente oder eine benannte Auswahl verlangt (z. B. „alles aus
   dem Postfach info@…“): erst die Vorschau `papierkram dokumente entfernen <ref>… | --mail-adresse ADRESSE` zeigen
   (offene Fristen und „bleibt, weil auch aus …“ nennen), dann auf sein Wort `… --ja --grund "<sein Grund>"`. Was so
   entfernt wurde, lässt der Eingang danach aus (Grund `entfernt`; auch `dokumente mailtexte` nimmt dieses Gespräch samt Zuwachs nicht mehr); zurück nur auf sein Wort mit
   `papierkram dokumente entfernen --wiederzulassen <id>` (`--liste` zeigt den Vermerk).
   **Ausschließen**, was nie ins Archiv soll (z. B. Anhänge von Phishing-Mails auf der Liste „nicht aufgenommen“), nur wenn
   Gunnar es für benannte Einträge verlangt: erst die Vorschau `papierkram dokumente ausschliessen <eintrag>…` zeigen (der
   `eintrag` steht in `nicht-aufgenommen`, ganz in `--json`), dann auf sein Wort `… --ja --grund "<sein Grund>"`. Kein Lauf
   öffnet die Quelle danach mehr (Grund `ausgeschlossen`, kein Fehler); zurück nur auf sein Wort mit
   `papierkram dokumente ausschliessen --wiederzulassen <eintrag>` (`--liste` zeigt den Vermerk).
9. **Bericht** (unten). Importe sichern selbst; sonst nichts weiter anstoßen.

## Ein Scan-Stapel liegt im Eingang

Rohe Scanner-Einzüge (`Scan<Datum>_<Zeit>.pdf`, Seiten ohne Textebene, Trennzettel zwischen den Haufen) lässt `papierkram eingang`
liegen („Scan-Stapel - wird von 'papierkram scan lauf' verarbeitet“); sie gehören zu `papierkram scan lauf` (`docs/scan.md`).

1. **Erst die Vorschau:** `papierkram scan lauf --dry-run` (sendet nichts, kopiert nichts). Gunnar nennen: Stapel, Seiten, gesperrte
   Stapel (aus `lokal/`, privater Name, Bankregel: nie an die API), geschätzte Kosten. Ein Scan hat keine Textebene: auf Bankdateien
   und Vertrauliches im normalen Eingang achten und Gunnar fragen.
2. **Den bezahlten Lauf nie von selbst:** `papierkram scan lauf` (Geld, jedes Seitenbild geht an die API) nur nach Gunnars Ja zu dieser
   Schätzung; Kostendeckel `--budget USD` auf seinen Betrag, bei großen Stapeln `--parallel 8`, `--gruendlich` nur auf sein Wort.
   Endet der Lauf am Budget, ein neuer Lauf macht aus dem Cache weiter und zahlt nichts doppelt: Gunnar fragen, nicht selbst erhöhen.
3. **Danach `papierkram scan stand` und die Prüfseite `daten\scan\pruefung.html`:** berichten, wie viele Dokumente abgelegt wurden,
   wie viele Seiten leer oder Sichtschutz waren, die Trennzettel mit ihrem Kürzel, fehlende Seiten (`scan_hinweis`), unklare Seiten und
   Dokumente mit offenem Bereich (Zettel noch nicht gescannt), dazu den Pfad der Prüfseite.
4. **Nie eine Gruppierung von sich aus ändern:** `scan trennen|verbinden|seite|trenner` und `dokumente bereich` nur auf Gunnars
   Entscheidung (sie ändern den Plan und ersetzen ein abgelegtes Dokument). Nie von Hand in `daten\scan\` schreiben.

## Bericht an Gunnar (deutsch, knapp)

- Eine Zeile: wie viele Dokumente abgelegt, wie viele schon da (davon als Fassung abgelegt),
  wie viele fehlgeschlagen, ob das Budget gestoppt hat.
- **Handeln** nach Dringlichkeit: was, bis wann, Betrag, Überfälliges zuerst.
- **Neu abgelegt:** je Dokument eine Zeile (Absender, Titel, Akte).
- **Nicht aufgenommen:** die gescheiterten Quellen einzeln mit Grund und dem, was Gunnar tun kann; die
  ausgelassenen als Zahlen je Grund (`papierkram dokumente nicht-aufgenommen`).
- **Fehlgeschlagen:** welche Datei, warum; sie bleibt im Eingang liegen. Ein als Kontoauszug abgelehntes
  Dokument wird gemeldet und nie erzwungen (kein `--lokal`, nicht umbenennen oder verschieben); ob es mit
  `--lokal` abgelegt werden soll, entscheidet Gunnar.
- **Mögliche Dubletten:** Paare, die Gunnar prüfen soll (verknüpft wird nichts ohne sein Wort).
- **Kostenzeile** aus der Ausgabe von `intake` (Tokens und geschätzte USD; eine Schätzung, etwas hoch).
- Am Ende höchstens 3–5 konkrete Fragen („Gehört das Schreiben von X zur Akte Y?“, „Ist die Rechnung
  vom 14.11. bezahlt?“), keine allgemeinen.

## Regeln

- Keine Anlage- oder Rechtsberatung: Fakten, Beträge und Fristen nennen und die Entscheidung benennen,
  die bei Gunnar liegt („Widerspruch bis 15.12. möglich – Entscheidung: einlegen oder nicht“).
- Den API-Schlüssel (`CLAUDE_API_KEY`, `.env`) nie lesen, anzeigen, kopieren oder ausgeben.
- Kontoauszüge gehen nie an die API (Ordner aus `regeln/archivquellen.toml`, von `banking` erkannte Auszüge,
  Stichwortverdacht). `[ordner] bankunterlagen` sperrt einen Ordner ganz; aus einem Ordner in
  `bankunterlagen_gemischt` gehen nur Text-PDFs, die die Prüfung bestehen, an die API - Bilder, CSV, Tabellen,
  Office-Dateien, ZIP-Archive, Scans und alles Unprüfbare dort werden abgelehnt. Vor jedem echten Lauf über einen
  Baum mit gemischtem Bankordner die Vorschau mit `--dry-run --ausfuehrlich` lesen: die Gruppe „aus gemischten
  Bankordnern für die API freigegeben“ nennt jede Datei, die von dort gesendet würde; Auffälliges Gunnar vorlegen.
  Außerhalb der Bankordner lässt sich ein Scan ohne Textebene nicht erkennen: in der Vorschau auf Bankdateien
  achten. `regeln/archivquellen.toml` nur vorschlagen, nicht ändern. Einzige Ausnahme: `[freigabe]
  bankunterlagen_sha256` - nur auf Gunnars ausdrückliche Anweisung für benannte Dateien deren SHA-256 eintragen
  (mit Datum und Anlass als Kommentar), dann Vorschau (Gruppe „von Gunnar freigegebene Bankunterlage“), dann der Lauf.
- Der Typ regelt den Weg (`documents/filetypes/file_types.py`, `docs/archiv.md` „Andere Dateitypen“); die Liste der
  Endungen nicht aus dem Kopf nennen. Echte API-Aufrufe, auch die kurzen Kopf-Aufrufe für lokal gelesene Typen, nur auf Gunnars
  Anweisung. Eine als `bankunterlage` abgelehnte Tabelle legt nur Gunnars Wort mit `--lokal` ab. Entpackte ZIP-Mitglieder
  (`daten\inbox\_entpackt\`) nie von Hand anfassen.
- Reine Textaufrufe (Kopf lokal gelesener Typen und Mail-Gespräche, `.txt`, Einordnung) gehen pseudonymisiert an die API
  (`[pseudonym]` in Gunnars `settings.toml`, `docs/archiv.md` „Pseudonymisierte Textaufrufe“); Begriffsliste und Schalter
  `familiengespraeche_zur_api` setzt nur Gunnar, Agenten schlagen die Zeilen vor. `dokumente mailtexte --namen-nachholen` ist ein
  echter API-Aufruf (kostet Geld): nur auf Gunnars Anweisung, immer erst `--dry-run`, dann der Lauf mit `--budget`. Mit dem
  Schalter bekommen auch Scan-Dokumente mit privatem Namen den pseudonymisierten Kopf; schon abgelegte holt der nächste
  `scan lauf` nach (Vorschau: „Köpfe nachholen“ mit Kosten). Der Hinweis „Antwort nennt einen geschützten Begriff … der nicht
  gesendet wurde“ ist kein Fehler (Antwort gespeichert): Gunnar die Zahl nennen, nie den Begriff. Im Bericht nur
  Zahlen nennen, nie Begriffe der Liste.
- `dokumente einstufen` (ohne `--dry-run`) ist ein echter API-Aufruf (ein kleiner pseudonymisierter Textaufruf je Dokument, kostet Geld): nur auf
  Gunnars Anweisung, immer erst `--dry-run`, dann der Lauf mit `--budget`. Lokale und zurückgehaltene Papiere bekommen keinen Aufruf, nur die
  Schätztabelle (`docs/archiv.md` „Einstufung“); `regeln/einstufung.toml` (Maßstab, Katalog) ändert nur Gunnar, Agenten schlagen Zeilen vor.
- Dateien in `daten\inbox\dokumente\lokal\` gehen nie an die API; nicht verschieben, um sie doch zu
  transkribieren. Auch `nur_lokal`-Dokumente nicht mit `--api-erlauben` freigeben, außer Gunnar will es
  ausdrücklich. Mit `--lokal` werden auch Scans, Bilder, lokal unlesbare, geschützte und beschädigte Dateien
  abgelegt - ohne Abschrift (`modell = "ohne Abschrift: <Grund>"`, Titel aus dem Dateinamen); die Vorschau zählt
  sie („nur lokal ohne Abschrift abgelegt“). Gunnar so ein Papier mit Grund nennen, nicht von selbst transkribieren.
- Ein Inhalt, für den die API schon bezahlt wurde und der nicht abgelegt werden konnte („schon bezahlt und
  gescheitert“, Grund `api_fehler`), wird nie von selbst noch einmal gesendet. `--nochmal` sendet ihn mit Absicht
  und **kostet wieder Geld**: nur auf Gunnars ausdrückliche Anweisung, wie jeder echte API-Aufruf; Kosten und
  Grund des ersten Fehlschlags vorher nennen.
- Scheitert eine Datei, bleibt sie im Eingang: sagen, welche und warum (Typ, zu groß, nicht lesbar,
  API-Fehler, Verweigerung, abgeschnittene Antwort). Nichts von Hand ins Archiv kopieren.
- Opus (`--modell claude-opus-5-5`, teurer) nur für Handschrift oder schlechte Scans und erst nach Rückfrage:
  `papierkram dokumente transkribieren <ref> --modell claude-opus-5-5`.
- Nie von Hand in `daten\dokumente\` schreiben oder löschen (auch nicht `entfernt.toml`); Schlagwörter, Akten,
  Neu-Transkription und Entfernen nur über `papierkram`. `dokumente entfernen --ja` nur auf Gunnars ausdrückliche
  Anweisung für benannte Dokumente oder eine benannte Auswahl, nie aus eigener Annahme. Nichts committen (Dokumente liegen nie in git). Nie `git clean`.
- Dokumentinhalte an keinen anderen Webdienst schicken; Namen Dritter und Kontonummern nicht in den Bericht.
