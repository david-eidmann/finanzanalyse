# Automatisierung des Bankabrufs

Stand der Recherche: 2026-11-27. Entscheidungsdokument, keine Implementierungsbeschreibung.

## Zweck

Kontoumsätze sollen automatisch (oder mit minimalem Handgriff) in die Datenbank gelangen, statt per
manuellem Export aus dem Online-Banking. Zuständig wäre das Modul `automation/` (Bankabruf, Eingangsordner-Überwachung); angelegt ist bisher nur
`papierkram eingang` (Sortierer für den schnellen Eingang `inbox/`, `archiv.md`), der Bankabruf fehlt noch; der Import selbst liegt im Modul `banking`. Sicherung und Restore sind in
[backup.md](backup.md) beschrieben, die Gesamtstruktur in [architecture.md](architecture.md).

Kennzeichnung unten: **verifiziert** = durch eine gelesene Quelle belegt, **unverifiziert** = nicht
bestätigt (Abwesenheit von Belegen ist kein Gegenbeweis).

## Möglichkeiten je Bank

### Sparkasse

- FinTS per `python-fints` 5.0.1 (Python 3.13 laut Klassifizierern unterstützt): **verifiziert**
  (PyPI). Decoupled TAN (pushTAN) ist implementiert, ebenso PDF-Kontoauszüge (`HKEKA`):
  **verifiziert** (Doku/PRs). Welche Banken `HKEKA` anbieten: **unverifiziert**.
- Funktioniert für mehrere Sparkassen; bekannte Schwäche: manche verlangen bei jeder Verbindung eine
  TAN, außer die gespeicherte `system_id` wird wiederverwendet (Workaround dokumentiert in Issue #174):
  **verifiziert**. Dass es für die eigene Sparkasse funktioniert: **unverifiziert** (nur Test zeigt es).
- Dass FinTS bei Sparkassen für Privatkunden weiter angeboten wird: nur indirekt belegt (Hibiscus
  2.12.4 vom 2026-05-05, Enable Banking nennt S-pushTAN/chipTAN); keine offizielle Sparkassen-Seite,
  kein angekündigtes Ende gefunden. Schalter zum Freischalten in der Online-Filiale und FinTS-URL-Ermittlung:
  **unverifiziert**.
- Abruftiefe der Umsätze per FinTS: **unverifiziert** (PSD2: älter als 90 Tage typischerweise nur mit SCA).
- PSD2-Weg über Enable Banking: Sparkasse ist abgedeckt (Auswahl der regionalen Sparkasse,
  Redirect, S-pushTAN oder chipTAN; Kreditkartenkonten nicht): **verifiziert**.
- CSV-Export aus dem Online-Banking: Standardweg, manuell.

### Consorsbank

- Offizielle Aussage (XS2A-Seite): FinTS/HBCI und Screen-Scraping werden nicht gesperrt; FinTS-Login
  braucht zusätzlich OTP/TAN: **verifiziert**. Zugang: Kontonummer plus dreistellige
  Berechtigtennummer; TAN aus der neuen Consorsbank-App (SecurePlus/photoTAN wird abgelehnt, Fehler
  9941): **verifiziert**; das Abschaltdatum der alten Verfahren ist widersprüchlich (April bis Juni 2026).
- `python-fints`: die Standard-Version hat Probleme mit Consorsbank; Korrekturen existieren nur in den
  offenen, nicht reviewten PRs #210 und #218 (Fork nötig): **verifiziert**. Giro-Umsätze mit gepatchtem
  Fork: plausibel; Tagesgeld, Depotbestände, PDF-Auszüge per FinTS: **unverifiziert**.
- FinTS-Endpunkt-URL: **unverifiziert** (Bank verweist auf xs2a@consorsbank.de).
- Enable Banking für Consorsbank: **unverifiziert** (nicht auf der DE-Marktseite, Liste nicht lesbar).
- Hibiscus/Banking4 mit Consorsbank: bekannte Probleme **unverifiziert**; Banking4-Anleitung belegt den Login.
- Fazit: FinTS ist bei Consorsbank schwächer als bei der Sparkasse. CSV-Export bleibt der Weg.

## Stufenplan

1. **Eingangsordner (Basis, für beide Banken).** Exporte werden in `daten/inbox/` abgelegt;
   `papierkram import --inbox` importiert idempotent und archiviert. `automation/` kann den Ordner
   überwachen (watchdog, eigenes Design). Keine Zugangsdaten gespeichert, TAN-Aufwand bleibt manuell.
   Wird unabhängig von allen weiteren Stufen umgesetzt.
2. **Sparkasse per FinTS mit `python-fints`.** Voraussetzung ist eine eigene Produkt-ID bei der
   Deutschen Kreditwirtschaft: ausgefülltes Formular per E-Mail an registrierung@hbci-zka.de
   (Seite: fints.org, Produktregistrierung); man erhält eine Produktregistrierungsnummer, die im
   Element "Produktbezeichnung" gesendet wird. Dauer üblicherweise 10-15 Werktage, derzeit kostenlos
   (Aussage der DK laut Issue-Tracker); die Nummer darf nicht im veröffentlichten Quelltext stehen.
   Ob Privatpersonen akzeptiert werden: **unverifiziert**, kein Ablehnungsbericht gefunden; praktischer
   Test ist der Antrag. Danach: `system_id` persistieren (vermeidet TAN pro Lauf), pushTAN
   decoupled; TAN etwa alle 90 Tage zu erwarten.
   **Consorsbank** bleibt in dieser Stufe beim CSV-Export (Stufe 1).
3. **Enable Banking als Alternative** (PSD2-Aggregator). "Restricted production": kostenlos für private,
   nicht kommerzielle Nutzung, nur selbst verknüpfte Konten, gilt bis zu einem Vertragsschluss (kein
   Zeitlimit genannt, Kontenanzahl nicht genannt); API-Autorisierung bleibt nötig, eigene
   App-Registrierung mit Schlüssel/Zertifikat (Details **unverifiziert**). Vorteil: keine PIN
   gespeichert. Nachteile: Redirect-Einwilligung muss erneuert werden (Gültigkeit je Bank im Feld
   `maximum_consent_validity`, für Sparkasse **unverifiziert**); Historie über 90 Tage ggf. mit
   zusätzlicher SCA (`transactions_extended_history`), Sparkasse-Tiefe **unverifiziert**.
4. **Optional Hibiscus** (GUI, PIN/TAN, pushTAN; Servermodus, REST/XML-RPC, H2/MySQL laut Produktseite).
   Headless-Betrieb und Auslesen aus Python **unverifiziert**; da je Sync eine TAN nötig ist, nur in
   TAN-freien Zeitfenstern nützlich.

Nicht in Frage kommen: GoCardless Bank Account Data (Neuanmeldungen abgeschaltet), Tink/Yapily/Plaid
(Unternehmenspreise, eIDAS-Zertifikat). Playwright-Automatisierung des Online-Bankings nur als letzter
Ausweg (siehe Risiken).

## Risiken für den Kontoinhaber

- **PIN/Zugangsdaten speichern**: FinTS braucht Anmeldename und PIN im Zugriff des Programms; liegen
  sie im Klartext oder für jeden Prozess des Windows-Benutzers lesbar, ist das ein Angriffsziel
  (Einschätzung; Ablage über Credential Manager/keyring, nie im Repo oder in der Datenbank).
- **TAN/SCA**: SCA bei Ersteinwilligung und mindestens alle 90 Tage (Bundesbank-FAQ, Sparkassen-Login
  alle 180 Tage); ein FinTS-Abruf kann je Bank trotzdem eine TAN verlangen. Vollautomatik ist daher nur
  eingeschränkt möglich; genaues Verhalten je Bank **unverifiziert**.
- **Sperrung bei Fehlversuchen**: wiederholte falsche PIN/TAN kann den Zugang sperren (Einschätzung);
  Abruf-Skripte müssen bei Authentifizierungsfehlern sofort abbrechen, nicht wiederholen.
- **Haftung/AGB**: ob und wie die Bank die Nutzung eigener Software mit PIN/TAN in den AGB behandelt,
  wurde nicht geprüft; Weitergabe der PIN an Dritte ist üblicherweise AGB-relevant (Einschätzung, vor
  Einsatz die AGB der Bank lesen).
- **Drittanbieter sieht Daten**: bei Enable Banking laufen Umsätze über deren Dienst
  (Einschätzung/selbstverständlich); bei FinTS direkt Bank und lokales Programm.
- **Produkt-ID**: gehört dem Antragsteller und darf nicht veröffentlicht werden; das Repo darf sie
  nicht enthalten.
- **Wartung**: `python-fints` ist "maintained, but with limited capacity"; Reviews dauern lange
  (Consorsbank-PRs offen): **verifiziert**. Ein Fork bedeutet eigenen Pflegeaufwand.
- **Playwright/Scraping**: AGB-/Sperrrisiko und pushTAN bei jedem Login/Export machen es unpraktisch;
  PIN-Ablage wäre nötig (Einschätzung, ohne gesammelte Quellen).

## Verschlüsselung der Datenbank

Bedrohungsmodell: verlorener Laptop und abgeflossene Cloud-Sicherung.

- Laufende DB: normales SQLite auf BitLocker-geschütztem Systemlaufwerk (deckt Laptopverlust ab, kein
  Code nötig).
- Sicherungen im Cloud-Ordner vor dem Sync verschlüsseln (age, siehe [backup.md](backup.md)); Schlüssel
  getrennt von der Cloud aufbewahren (Passwortmanager), nicht im synchronisierten Ordner.
- Optional, falls Verschlüsselung in der Datei gewünscht: SQLCipher über das offizielle `sqlcipher3`
  0.6.5 (cp313 win_amd64 vorhanden, **verifiziert** per PyPI-API 2026-11-27) oder `apsw-sqlite3mc`
  3.54.1.0 (ebenfalls cp313-Wheel); Schlüssel aus keyring. SQLAlchemy-Kompatibilität **unverifiziert**;
  vorher in einem Wegwerf-venv mit `pip install --only-binary :all:` prüfen. `sqlcipher3-binary` hat
  keine Windows-Wheels. Credential Manager/DPAPI binden den Schlüssel an den Windows-Benutzer, jeder
  Prozess dieses Benutzers kann ihn lesen (Einschätzung/Allgemeinwissen).
- DuckDB bietet ab 1.4 native Verschlüsselung (AES-256-GCM), erfüllt laut eigener Aussage noch nicht
  NIST-Anforderungen; für diesen Zweck nicht relevant, da SQLite genutzt wird.

## Quellen

- https://pypi.org/project/fints/
- https://github.com/raphaelm/python-fints
- https://python-fints.readthedocs.io/en/latest/upgrading_3_4.html
- https://python-fints.readthedocs.io/en/latest/quickstart.html
- https://python-fints.readthedocs.io/en/latest/tans.html
- https://github.com/raphaelm/python-fints/issues?q=decoupled
- https://github.com/raphaelm/python-fints/issues/174
- https://github.com/raphaelm/python-fints/pull/164
- https://github.com/raphaelm/python-fints/pull/210
- https://github.com/raphaelm/python-fints/pull/218
- https://www.fints.org/de/hersteller/produktregistrierung
- https://github.com/Speicherstadt/haben/issues/654
- https://github.com/extdev-gmbh/fints2camt
- https://maltewinckler.github.io/swen/concepts/fints/
- https://www.sparkasse.de/unsere-loesungen/privatkunden/rund-ums-konto/psd2.html
- https://bundesbank.de/action/de/800306/bbksearch
- https://www.pcwelt.de/?p=1144156
- https://www.sparkasse-amberg-sulzbach.de/content/dam/myif/spk-amberg-sulzbach/work/dokumente/pdf/allgemein/kurzanleitung-hbci-freischaltung.pdf
- https://www.willuhn.de/products/hibiscus/
- https://medium.com/@subsembly/51cfdc1b311b
- https://www.consorsbank.de/web/Service/XS2A
- https://help.fino.digital/en/support/solutions/articles/80000616990-consorsbank-formerly-dab-bnp-paribas-
- https://help.outbankapp.com/en/kb/articles/consorsbank-abfrage-in-outbank
- https://bank-code.net/blz-sort-codes/76030080-bnp-paribas-niederlassung-deutschland-049354
- https://dev.to/johnfrandsen/gocardless-bank-account-data-alternatives-what-to-use-when-signups-are-disabled-326d
- https://docs.firefly-iii.org/how-to/data-importer/import/gocardless/
- https://enablebanking.com/docs/api/linked-accounts/
- https://enablebanking.com/terms
- https://enablebanking.com/docs/markets/de/
- https://enablebanking.com/docs/api/reference/
- https://docs.firefly-iii.org/tutorials/data-importer/eb/
- https://duckdb.org/2025/11/19/encryption-in-duckdb.html
- https://www.pypi.org/project/sqlcipher3-wheels
- https://simple-repository.app.cern.ch/project/sqlcipher3-wheels
- https://github.com/laggykiller/sqlcipher3
- https://github.com/utelle/apsw-sqlite3mc
