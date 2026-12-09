# Sicherung und Wiederherstellung

Code: `src/papierkram/backup/`. Vorgabe: `docs/architecture.md`, Abschnitt „Backup und Verschlüsselung“.

## Was gesichert wird

| Was | Lokal (`daten\backups`, unverschlüsselt) | Cloud (`[backup] cloud_dir`, nur verschlüsselt) |
|---|---|---|
| Datenbank `finanz.db` | `finanz-JJJJ-MM-TT.db` | `db\finanz-JJJJ-MM-TT.db.age` |
| `settings.toml` | `settings-JJJJ-MM-TT.toml` | `db\settings-JJJJ-MM-TT.toml.age` |
| `state.toml` (was das Programm sich merkt: Kennung des Cloud-Ordners; ältere Sicherungen haben sie nicht) | `state-JJJJ-MM-TT.toml` | `db\state-JJJJ-MM-TT.toml.age` |
| Rohdateien `daten\bank\…` | – (liegen ja schon in `daten\`) | `bank\<SHA-256>.age`, je Inhalt einmal |
| Verzeichnis der Rohdateien | – | `bank_manifest.json.age` (Pfad → SHA-256, Größe, Datum, `missing_since`, `replaced`) |
| Dokumentenarchiv `daten\dokumente\…` (Originale und Begleitdateien, die Vermerke `entfernt.toml` und `ausgeschlossen.toml`, `docs/archiv.md`) | – (liegen ja schon in `daten\`) | `dokumente\<SHA-256>.age`, je Inhalt einmal |
| Verzeichnis des Archivs | – | `dokumente_manifest.json.age` (wie das Bank-Manifest; Pfade relativ zu `daten\dokumente`) |
| Karten `daten\karten\…` (Personen, Konten, Unterschriften unter `unterschriften\<kürzel>\`; `docs/karten.md`) | – (liegen ja schon in `daten\`) | `karten\<SHA-256>.age` und `karten_manifest.json.age`, gleiche Mechanik wie das Archiv (veränderlich: eine geänderte Karte wird ohne Warnung neu hochgeladen, der frühere Stand bleibt) |
| Entwurfsbuch `daten\mail_entwuerfe\…` (`buch.json`, `texte\<nr>_eingabe.txt`, `texte\<nr>_entwurf.txt`; `docs/mail.md`, „Entwürfe“) | – (liegt ja schon in `daten\`) | `mail_entwuerfe\<SHA-256>.age` und `mail_entwuerfe_manifest.json.age`, gleiche Mechanik wie die Karten (veränderlich: `buch.json` ändert sich mit jedem Entwurf und jeder Prüfung) |
| öffentlicher Schlüssel | – | `recipient.txt` (nicht geheim) |
| Kennung des Cloud-Ordners | – (steht als `[backup] cloud_id` in `state.toml`) | `cloud_id.txt` (Zufallswert, nicht geheim) |

Nicht gesichert: `mail_index.db` (Cache, neu aufbaubar), das Log, `inbox\` (der Eingang, auch `inbox\dokumente\`),
die gemerkten Urteile der Namens-Einordnung `namen_einordnung.json` (ohne sie fragt `dokumente mailtexte` erneut und
zahlt die Aufrufe noch einmal), die Berichte in `reports\` (neu erzeugbar mit `papierkram report`) und die Sperrdatei
des Archivlaufs `archivlauf.lock`; gesichert werden nur die Dateien der Tabelle oben. `akten\` (`akte.toml`, Notizen) sichert Git; Dokumente liegen nicht in Git, sie stehen nur im Archiv `daten\dokumente\` und damit in dieser Sicherung.

- **Snapshot** über die SQLite-Backup-API (konsistent, auch während die DB offen ist), geschrieben als
  `temp_<name>` und atomar umbenannt – ein Sync-Client sieht nie eine halbe Datei. Die Kopie wird mit
  `PRAGMA integrity_check` geprüft, bevor sie die Tagesdatei ersetzt; eine beschädigte Datenbank ergibt einen
  Fehler, die älteren Sicherungen bleiben, die Rotation entfällt.
- **Ohne Migration:** `papierkram backup run` (und `restore`) nimmt die Datenbank in dem Schema-Stand, in dem
  sie ist – es migriert nicht vorher. Eine fehlschlagende Migration blockiert also nie die Sicherung, die
  vor ihr schützen soll; die Migration legt ihre eigene Sicherheitskopie an (siehe unten).
- **Tagesdateien:** ein zweiter Lauf am selben Tag ersetzt den Stand des Tages.
- **Rotation** (lokal und Cloud getrennt): die neuesten `keep_days` (Standard 10) Tagesstände bleiben,
  von jedem älteren Monat nur der neueste.
- **Rohdateien** gehen unter ihrem SHA-256 in die Cloud, damit Dateinamen (Kontonummern) dort nicht
  lesbar sind. Was schon da ist, wird nicht erneut hochgeladen. Das Manifest wächst nur: eine lokal
  gelöschte Datei behält ihren Eintrag (`missing_since`) und lässt sich zurückholen. Ändert eine Rohdatei ihren Inhalt, warnt der Lauf, das Manifest behält den SHA-256
  des früheren Inhalts in `replaced`, und die frühere Kopie bleibt in der Cloud.
- **Dokumentenarchiv** (zweiter gespiegelter Baum, gleiche Mechanik wie die Rohdateien: `MirroredTree`,
  `TreeManifest`): je Datei einmal unter ihrem SHA-256, Pfade im Manifest relativ zu `daten\dokumente`.
  Der Cloud-Ordner verrät Anzahl, Größen und Änderungszeiten der archivierten Dokumente (die Blob-Namen sind
  undurchsichtige SHA-256, die Inhalte verschlüsselt).
  Übergangen werden `temp_*` (halb geschriebene Dateien), Punktdateien und -ordner, `desktop.ini` und
  `Thumbs.db`. Anders als die Bankdateien ist der Baum **veränderlich**: Original-PDFs ändern sich nie, aber
  die Begleitdatei (`.md`: Kopf und Abschrift) ändert sich bei jedem `tag add`, jeder Neu-Transkription,
  jeder Aktenzuordnung. Eine geänderte Begleitdatei wird **ohne Warnung** erneut hochgeladen, ihr früherer
  SHA-256 bleibt in `replaced` des Manifests und die frühere Kopie in der Cloud. Bei einer Bankdatei
  warnt der Lauf weiterhin.
- **Entfernte Dokumente** (`papierkram dokumente entfernen --ja`, `docs/archiv.md`, „Entfernen“): die einzige Ausnahme vom
  „Manifest wächst nur“. Jeder `backup run` liest den Vermerk `daten\dokumente\entfernt.toml` (Klasse
  `RemovedDocuments`) und löscht aus der Cloud-Kopie die Manifest-Einträge jedes dort genannten, nicht wieder
  zugelassenen Dokuments (über den Pfad von Original und Begleitdatei oder den SHA-256 von Original und Begleitdatei,
  samt früherer Stände in `replaced`): erst das neue Manifest, dann die Blobs, die kein anderer Eintrag mehr nennt.
  Liegt lokal wieder eine Datei unter dem Pfad, bleibt ihr Eintrag. Die Ausgabe nennt es („N entfernte Dokumente aus
  der Sicherung gelöscht“). Nur der Vermerk löst das aus: eine bloß fehlende Datei behält ihren Eintrag
  (`missing_since`). Ist der Vermerk unlesbar, wird nichts gelöscht und der Lauf warnt. Die lokalen Sicherungen
  (`daten\backups`) enthalten keine Archivdateien, nur DB-Stände; deren Indexzeilen verschwinden mit der Rotation.
  Ein wieder zugelassenes Dokument wird wie jede Datei neu gesichert, sobald es wieder im Archiv liegt. Der Vermerk
  selbst wird mitgesichert.
- **Sicherheitskopien:** vor jeder Schema-Migration einer bestehenden DB
  (`finanz-before-migration-…db`) und vor jedem Restore (`finanz-before-restore-…db`), je die neuesten 5. Dazu `finanz-before-damaged-…db`:
  Bytekopie einer Datenbank, die beim Restore nicht mehr lesbar war und ersetzt wurde (nie rotiert).
- **Automatik:** `BackupService.run_if_due()` sichert, wenn der neueste lokale Stand älter als
  `auto_after_hours` (Standard 6) ist; `ctx.backup_if_due()` läuft nach jedem Import (`import`, `depot import`), nach jedem Archivlauf, der etwas
  abgelegt hat (`dokumente intake`, `uebernehmen`, `mails`, `mailtexte`, `akten add`), und nach
  `dokumente transkribieren` (umhüllt
  `BackupService.run_if_due()` und zeigt fehlgeschlagene Ziele als `Achtung: Sicherung …`).
- Jedes Ziel wird für sich behandelt: fehlt das Cloud-Laufwerk oder der Schlüssel, entsteht trotzdem
  die lokale Sicherung, und `papierkram backup run` endet mit Fehlercode 1 und nennt den Grund.

## Kennung des Cloud-Ordners (falsches Laufwerk)

Zeigt der Cloud-Pfad (z. B. `G:\My Drive\backups\finanzanalyse`) auf ein anderes oder leeres Laufwerk –
Google Drive nicht gestartet, ein anderes Laufwerk unter demselben Buchstaben –, würde eine Sicherung dort
still einen neuen, leeren Sicherungsordner beginnen. Deshalb schreibt die erste Cloud-Sicherung eine
Zufallskennung nach `<cloud_dir>\cloud_id.txt` und als `[backup] cloud_id` in `state.toml` (zusammen mit dem
`cloud_dir`, zu dem sie gehört). `settings.toml` gehört Gunnar: das Programm legt sie nur beim ersten
`papierkram init` aus der Vorlage an und schreibt sie danach nie wieder (eigene Kommentare bleiben); alles, was
das Programm sich merkt, steht in `state.toml`. Jeder
weitere Lauf vergleicht beide und **verweigert** das Cloud-Ziel (die lokale Sicherung entsteht trotzdem,
Exit-Code 1), wenn

- das Laufwerk fehlt (`Laufwerk G:\ fehlt`) – dann wird auch mit `--adopt-cloud` nichts angelegt,
- der Ordner fehlt, obwohl schon dorthin gesichert wurde,
- der Ordner keine `cloud_id.txt` hat oder eine andere Kennung,
- beim ersten Mal der Ordner schon Dateien, aber keine Kennung enthält.

Ist es doch der richtige Ordner (bewusst neu angelegt, umgezogen, Kennung verloren):
`papierkram backup run --adopt-cloud` übernimmt ihn – eine vorhandene Kennung des Ordners wird nach
`state.toml` übernommen, sonst wird die eigene in den Ordner geschrieben. Kennt `state.toml` noch
keine Kennung (neuer Rechner, Einstellungen von vor der ersten Cloud-Sicherung) und hat der Ordner eine,
wird sie ohne Rückfrage übernommen (mit Hinweis): der Ordner ist dann sicher ein Sicherungsordner, und
`recipient.txt` stellt danach sicher, dass er zum selben Schlüssel gehört. Trägt Gunnar in `settings.toml`
einen anderen `cloud_dir` ein als den, zu dem die gespeicherte Kennung gehört, ist das ein neues Ziel: die
Kennung wird neu gelernt (der alte Ordner bleibt unberührt). `papierkram init --cloud-dir X` ändert eine
vorhandene `settings.toml` nicht, sondern nennt die Zeile `cloud_dir = "X"`, die Gunnar im Abschnitt `[backup]`
einträgt (Exit-Code 1, nichts geändert); bei der ersten Einrichtung steht X gleich in der Vorlage.
`verify` meldet eine fehlende oder fremde Kennung als
Problem; `restore` prüft sie nicht (er soll gerade auf einem neuen Rechner aus einem gewählten Ordner
funktionieren).

### Übergang: `cloud_id` in älteren `settings.toml`

Frühere Versionen schrieben die Kennung als `[backup] cloud_id` in `settings.toml`. Die Zeile wird weiter
akzeptiert: Hat `state.toml` noch keine Kennung, die `settings.toml` aber eine, wird sie einmal in
`state.toml` übernommen (zusammen mit dem aktuellen `cloud_dir`) und benutzt. Das geschieht an einer Stelle
(`CloudIdentity.settle`, aufgerufen von `AppContext` bei jedem Kommando, das die Datenbank öffnet, und bei
`backup run`/`verify`, auch wenn eine Migration fehlschlägt). Dabei steht einmal:
`Gunnar, die Kennung des Cloud-Ordners steht jetzt in state.toml; die Zeile cloud_id in settings.toml wird
nicht mehr gelesen - du kannst sie löschen (das Programm ändert die Datei nicht).`
Haben beide Dateien verschiedene Kennungen, bricht das Kommando mit einem Fehler ab, der beide Dateien
nennt. Eine bereits übernommene Zeile bleibt danach harmlos, auch wenn sich die Kennung später ändert.

## Verschlüsselung

Format **age** (<https://age-encryption.org/v1>), X25519-Schlüssel, erzeugt mit `pyrage`. Jede
`.age`-Datei lässt sich ohne diesen Code mit dem Standardwerkzeug `age` entschlüsseln.

- Der geheime Schlüssel (`AGE-SECRET-KEY-1…`) liegt in der Windows-Anmeldeinformationsverwaltung,
  Eintrag `[backup] keyring_service` (Standard `finanzanalyse`, der frühere Produktname - bleibt, sonst fände ein neuer Rechner den Schlüssel
  vor `backup restore --settings` nicht), Benutzer `backup-age-identity`.
- `papierkram backup key create` erzeugt ihn und zeigt ihn **einmal** an → sofort in den Passwortmanager.
  `papierkram backup key show` zeigt ihn erneut, `--public` nur den öffentlichen Teil (`age1…`).
- Ein Cloud-Ordner gehört zu genau einem Schlüssel (`recipient.txt`); ein anderer Schlüssel wird
  abgewiesen, statt Sicherungen mit zwei Schlüsseln zu mischen.
- age verschlüsselt an einen öffentlichen Schlüssel: Die Cloud-Kopie ist vertraulich, aber nicht manipulationssicher – wer in den Cloud-Ordner schreiben kann, kann Dateien ablegen. Restore prüft deshalb das Manifest (nur relative Pfade, Hex-Hashes) und die Datenbank, bevor etwas ersetzt wird.
- `papierkram backup key import` nimmt den Schlüssel eingefügt oder per Pipe (Anführungszeichen, Leerzeichen und eine PowerShell-Bytereihenfolge-Marke werden ignoriert).
- **Ohne den Schlüssel ist die Cloud-Sicherung wertlos.**

## Kommandos

```
papierkram init --cloud-dir "G:\My Drive\backups\finanzanalyse"   Cloud-Ziel eintragen (erste Einrichtung; sonst nennt es die Zeile für settings.toml)
papierkram init --new-db                                         leere DB, obwohl Sicherungen existieren
papierkram backup key create                                     Schlüssel erzeugen (einmal anzeigen)
papierkram backup run [--adopt-cloud]                            jetzt sichern (--adopt-cloud: Cloud-Ordner bewusst übernehmen)
papierkram backup verify [--full]                                prüfen (--full: jede Bank- und Archivdatei entschlüsseln)
papierkram backup restore [--source local|cloud] [--date JJJJ-MM-TT | --file PFAD]
                          [--settings] [--bank] [--dokumente] [--karten] [--mail-entwuerfe] [--cloud-dir PFAD]
```

`[backup] cloud_dir` muss ein absoluter Pfad sein (ein relativer in `settings.toml` wird abgewiesen; `--cloud-dir` auf der Kommandozeile wird absolut gemacht).

`verify` prüft den neuesten lokalen Stand (`PRAGMA integrity_check`, Fremdschlüssel, `schema_migration`),
entschlüsselt den neuesten Cloud-Stand in einen temporären Ordner unter `daten\` und prüft ihn ebenso,
liest die Cloud-Einstellungen und kontrolliert, dass jede Datei in `daten\bank`, `daten\dokumente`, `daten\karten` **und** `daten\mail_entwuerfe` gesichert ist (verschlüsselte Kopie und Manifest-Eintrag; mit `--full` wird jede entschlüsselt und mit ihrem SHA-256 verglichen). Ein Cloud-Stand, der älter ist als der neueste lokale,
wird als Problem gemeldet (das Cloud-Ziel schlägt fehl); jeder Teil wird für sich geprüft.

`restore --karten` holt fehlende Karten ebenso zurück (nur fehlende, nie überschreibend), `restore --mail-entwuerfe`
ebenso fehlende Dateien des Entwurfsbuchs. Je gespiegeltem Baum gibt es genau einen Schalter, benannt nach dem Baum
(`MirroredTree.restore_flag`: `mail_entwuerfe` → `--mail-entwuerfe`); der Hinweis von `papierkram init` nach einer
verlorenen Datenbank nennt sie aus derselben Liste.

`restore --dokumente` holt die Dateien des Archivs aus dem Cloud-Manifest zurück, aber nur die, die lokal
**fehlen** (jede Kopie wird gegen ihren SHA-256 geprüft). Eine vorhandene Datei mit anderem Inhalt wird nie
überschrieben; der Lauf vermerkt sie („lokal anders als in der Sicherung, später geändert?“). Eine fehlende
Datei, deren Inhalt lokal unter einem anderen Pfad liegt (von Hand verschoben), kommt nicht ein zweites Mal
zurück. Ein Dokument im Vermerk `entfernt.toml` (nicht wieder zugelassen) kommt nie zurück, auch wenn ein älteres
Manifest es noch nennt: der Vermerk wird zuerst zurückgeholt und dann gelesen, der Bericht nennt die Zahl („N von
Gunnar entfernte(s) Dokument(e) nicht zurückgeholt“); ist er unlesbar, ist das ein Problem und nichts wird
zurückgehalten. Beim Sichern wird eine Datei, die zwischen Auflisten und Hochladen verschwindet, übergangen (der
nächste Lauf vermerkt sie als fehlend), statt den ganzen Baum scheitern zu lassen. Kamen Dateien
zurück, weist er darauf hin, dass `papierkram dokumente reindex` nur nötig ist, wenn die Datenbank älter ist als
die zurückgeholten Dateien (der Index ist ein Spiegel der Begleitdateien, `docs/archiv.md`).

`restore` entpackt den gewählten Stand zuerst nach `temp_restore_finanz.db` und prüft ihn. Nur ein
heiler Stand ersetzt die DB; die bisherige wird vorher als `finanz-before-restore-…db` gesichert. Restore weigert sich, solange ein anderes Programm die Datenbank offen
hat; eine nicht mehr lesbare Datenbank blockiert ihn nicht (sie bleibt als `finanz-before-damaged-…` erhalten).

## Datenbank verloren

Findet `papierkram init` keine `finanz.db`, aber Sicherungen – lokal in `daten\backups` (Tagesstände und
Sicherheitskopien) oder verschlüsselt im Cloud-Ordner aus `settings.toml` bzw. `--cloud-dir` –, legt es
**keine** leere Datenbank an. Es zählt die Sicherungen auf, nennt den Weg zurück und endet mit Exit-Code 1:

```text
papierkram backup restore                                                 neuester lokaler Stand
papierkram backup restore --source cloud --settings --bank --dokumente --karten --mail-entwuerfe    aus der Cloud (--cloud-dir, falls settings.toml fehlt)
```

Ist der Cloud-Ordner nicht erreichbar (Laufwerk fehlt), gilt das ebenso – dort könnte die einzige Kopie
liegen. Nur `papierkram init --new-db` legt in diesem Fall bewusst eine leere Datenbank an.

## Neuer Rechner (mit diesem Code)

```powershell
git clone <repo> finanzanalyse; cd finanzanalyse
py -3 -m venv .venv; .venv\Scripts\pip install -e .
.venv\Scripts\papierkram backup key import          # Schlüssel aus dem Passwortmanager einfügen
# (nicht zuerst 'papierkram init': es fände die Cloud-Sicherungen und verwiese ohnehin auf restore)
.venv\Scripts\papierkram backup restore --source cloud --cloud-dir "G:\My Drive\backups\finanzanalyse" --settings --bank --dokumente --karten --mail-entwuerfe
.venv\Scripts\papierkram backup run                 # erster lokaler Stand
.venv\Scripts\papierkram backup verify
```

## Von Hand, ohne diesen Code

Werkzeug: `age` (<https://github.com/FiloSottile/age/releases>, eine einzelne `age.exe`).

1. Schlüssel aus dem Passwortmanager in eine Datei `key.txt` schreiben (eine Zeile
   `AGE-SECRET-KEY-1…`). Die Datei **außerhalb** des Repo-Ordners anlegen (in `.gitignore` steht sie nur als Sicherheitsnetz) und nach Gebrauch löschen.
2. Datenbank: `age -d -i key.txt -o finanz.db "G:\My Drive\backups\finanzanalyse\db\finanz-JJJJ-MM-TT.db.age"`
   – das Ergebnis ist eine normale SQLite-Datei (z. B. mit `sqlite3` oder DB Browser öffnen).
3. Einstellungen genauso: `age -d -i key.txt -o settings.toml …\db\settings-JJJJ-MM-TT.toml.age`
   (und `state.toml` aus `…\db\state-JJJJ-MM-TT.toml.age`, falls vorhanden; `restore --settings` holt beide).
4. Rohdateien: `age -d -i key.txt -o manifest.json …\bank_manifest.json.age`. Das JSON hat die Form
   `{"version": 1, "files": {"<bank>/<konto>/<datei>": {"sha256": "…", "size": …, "added": "…",
   "missing_since": null, "replaced": []}}}`. Für jeden Eintrag:
   `age -d -i key.txt -o "daten\bank\<pfad>" "…\bank\<sha256>.age"`.
   Zur Kontrolle: `certutil -hashfile <datei> SHA256` muss den Wert aus dem Manifest ergeben.
5. Dokumentenarchiv: genauso mit `…\dokumente_manifest.json.age` (gleiche Form, Pfade relativ zu
   `daten\dokumente`): `age -d -i key.txt -o "daten\dokumente\<pfad>" "…\dokumente\<sha256>.age"`.
   Zur Kontrolle `certutil -hashfile <datei> SHA256`. Hat eine Begleitdatei mehrere Stände, steht der
   neueste als `sha256` im Eintrag, die früheren in `replaced` (ihre Blobs liegen ebenfalls in
   `…\dokumente\`).

## Grenzen

- Jeder Lauf hasht das ganze Dokumentenarchiv (und die Bankdateien) neu; bei sehr vielen Dokumenten wird
  das spürbar.
- Alte Stände geänderter Begleitdateien (Blobs in `dokumente\`) werden nie aufgeräumt.
- Eine Begleitdatei, die seit dem letzten `backup run` geändert wurde, meldet `verify` als „noch nicht
  gesichert“, bis der nächste `backup run` sie hochgeladen hat.
- Ein älterer Stand einer Begleitdatei lässt sich nur von Hand zurückholen (Manifest, `replaced`, Schritt 5);
  `restore` bringt nur fehlende Dateien zurück und nie einen früheren Stand.
