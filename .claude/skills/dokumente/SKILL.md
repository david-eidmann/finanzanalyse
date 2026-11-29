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

Alles läuft über die CLI `finanz` im Repo `C:\data\privat\code\finanzanalyse`
(`.venv\Scripts\finanz …`; in Git Bash vorher `PYTHONIOENCODING=utf-8`). Doku: `docs/archiv.md`
(Archiv, Schlagwörter, Eingang, Suche, Fristen), `docs/akten.md`, `docs/backup.md`. Gunnar führt keine
Ablage: Er legt Dateien in `daten\inbox\dokumente\`, der Agent erledigt den Rest und fragt nur gezielt.
Mails mit Anhängen: Skill `/mails`; deren Anhänge erkennt `intake` (`daten\inbox\mail\<ID>\`).

## Ablauf

1. **Eingang ansehen:** `finanz dokumente intake --dry-run`. Je Datei: Typ, Größe, Seiten, Dublette,
   Route (`api` oder `lokal`), ob sie scheitern würde. Nennen, was wartet, wie viele Seiten insgesamt
   und welche Dateien an die API gingen. Liegt nichts im Eingang, weiter mit Schritt 4. Fehlt der
   API-Schlüssel, sagt der Lauf, wohin er gehört (`.env`); den Schlüssel nie anzeigen.
2. **Ablegen:** nur wenn Gunnar die Routine gestartet hat (oder ausdrücklich darum bat), ohne `--dry-run`:
   `finanz dokumente intake` (bei vielen Seiten erst `--limit N`). Das ist ein echter API-Aufruf und
   kostet Geld; Gunnars Start der Routine gilt als Anweisung, ein bloßes Nachfragen nach dem Stand nicht.
3. **Je neues Dokument berichten:** Was es ist (Absender, Titel, Datum, Betrag), was Gunnar bis wann tun
   muss (`handlungsbedarf`, `frist`, `faellig`), welche Akte erkannt wurde. Details: `finanz dokumente
   zeige <ref>` (`--text` nur, wenn die Abschrift gebraucht wird). Dubletten („schon da“) sind kein Fehler.
4. **Alles Offene:** `finanz dokumente fristen` (nach Datum, Überfälliges zuerst nennen; `--alle` nur auf
   Wunsch). Die Fristen der Verträge liefert `finanz akten list`.
5. **Akten zuordnen**, wo es eindeutig ist: `finanz dokumente akte <ref> <bereich/akte>`. Gibt es für
   einen neuen Vertrag noch keine Akte: `finanz akten new <bereich/akte> --titel …` anlegen und
   zuordnen. Im Zweifel Gunnar fragen, nicht raten.
6. **Abhaken**, was Gunnar als erledigt meldet: `finanz dokumente tag add <ref> erledigt` (Frist und
   Handlungsbedarf erledigt) bzw. `bezahlt` (Zahlung geleistet). Nur auf sein Wort, nie aus eigener Annahme.
7. **Suchen**, wenn Gunnar ein Papier sucht: `finanz dokumente suche <Wörter…> [--tag T]…`
   (`finanz dokumente liste --tag T` zum Stöbern). Treffer mit Titel, Datum, Absender und Pfad nennen; die
   Suche nennt den Schritt, der getroffen hat.
8. **Bericht** (unten). Importe sichern selbst; sonst nichts weiter anstoßen.

## Bericht an Gunnar (deutsch, knapp)

- Eine Zeile: wie viele Dokumente abgelegt, wie viele schon da, wie viele fehlgeschlagen.
- **Handeln** nach Dringlichkeit: was, bis wann, Betrag, Überfälliges zuerst.
- **Neu abgelegt:** je Dokument eine Zeile (Absender, Titel, Akte).
- **Fehlgeschlagen:** welche Datei, warum; sie bleibt im Eingang liegen.
- **Kostenzeile** aus der Ausgabe von `intake` (Tokens und geschätzte USD; eine Schätzung, etwas hoch).
- Am Ende höchstens 3–5 konkrete Fragen („Gehört das Schreiben von X zur Akte Y?“, „Ist die Rechnung
  vom 14.11. bezahlt?“), keine allgemeinen.

## Regeln

- Keine Anlage- oder Rechtsberatung: Fakten, Beträge und Fristen nennen und die Entscheidung benennen,
  die bei Gunnar liegt („Widerspruch bis 15.12. möglich – Entscheidung: einlegen oder nicht“).
- Den API-Schlüssel (`CLAUDE_API_KEY`, `.env`) nie lesen, anzeigen, kopieren oder ausgeben.
- Dateien in `daten\inbox\dokumente\lokal\` gehen nie an die API; nicht verschieben, um sie doch zu
  transkribieren. Auch `nur_lokal`-Dokumente nicht mit `--api-erlauben` freigeben, außer Gunnar will es
  ausdrücklich.
- Scheitert eine Datei, bleibt sie im Eingang: sagen, welche und warum (Typ, zu groß, nicht lesbar,
  API-Fehler, Verweigerung, abgeschnittene Antwort). Nichts von Hand ins Archiv kopieren.
- Opus (`--modell claude-opus-5-5`, teurer) nur für Handschrift oder schlechte Scans und erst nach Rückfrage:
  `finanz dokumente transkribieren <ref> --modell claude-opus-5-5`.
- Nie von Hand in `daten\dokumente\` schreiben oder löschen; Schlagwörter, Akten und Neu-Transkription nur
  über `finanz`. Nichts committen (Dokumente liegen nie in git). Nie `git clean`.
- Dokumentinhalte an keinen anderen Webdienst schicken; Namen Dritter und Kontonummern nicht in den Bericht.
