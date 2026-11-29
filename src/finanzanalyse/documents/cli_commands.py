"""Commands of the documents module beyond the pre-registered akten sync/list/add (docs/modules.md)."""

_P = "finanzanalyse.documents.commands."

COMMANDS = [
    ("akten new", "finanzanalyse.documents.commands.akten_new_command:AktenNewCommand",
     "neue Akte anlegen: Ordner, akte.toml-Vorlage, notizen.md"),
    ("dokumente reindex", _P + "dokumente_reindex_command:DokumenteReindexCommand",
     "Dokumentenindex aus den Begleitdateien neu aufbauen und Unstimmigkeiten zeigen"),
    ("dokumente liste", _P + "dokumente_liste_command:DokumenteListeCommand",
     "archivierte Dokumente auflisten (nach Schlagwort, Akte, offen)"),
    ("dokumente zeige", _P + "dokumente_zeige_command:DokumenteZeigeCommand",
     "ein Dokument mit allen Angaben (und Transkription) zeigen"),
    ("dokumente tag", _P + "dokumente_tag_command:DokumenteTagCommand",
     "Schlagwörter eines Dokuments setzen oder entfernen (add/remove)"),
    ("dokumente tags", _P + "dokumente_tags_command:DokumenteTagsCommand",
     "alle Schlagwörter mit Anzahl und Beschreibung; 'umbenennen <alt> <neu>' führt zusammen"),
    ("dokumente suche", _P + "dokumente_suche_command:DokumenteSucheCommand",
     "Volltext- und Schlagwortsuche, weitet bei null Treffern schrittweise aus"),
    ("dokumente fristen", _P + "dokumente_fristen_command:DokumenteFristenCommand",
     "offene Fristen, Zahlungen und Handlungsbedarf aus dem Archiv"),
    ("dokumente akte", _P + "dokumente_akte_command:DokumenteAkteCommand",
     "ein Dokument einer Akte zuordnen (oder mit --entfernen lösen)"),
    ("dokumente intake", _P + "dokumente_intake_command:DokumenteIntakeCommand",
     "Dokumente ins Archiv: Eingang inbox/dokumente/ (lokal/ nie an die API) oder Dateien; transkribiert, abgelegt"),
    ("dokumente transkribieren", _P + "dokumente_transkribieren_command:DokumenteTranskribierenCommand",
     "ein Dokument neu transkribieren; von Hand Geändertes bleibt (--alles ersetzt alles)"),
    ("dokumente mails", _P + "dokumente_mails_command:DokumenteMailsCommand",
     "Dokument-Anhänge ausgewählter Mails ins Archiv (Standard: PDFs aller Finanzmails; --dry-run zuerst)"),
    ("dokumente uebernehmen", _P + "dokumente_uebernehmen_command:DokumenteUebernehmenCommand",
     "Dokumente aus akten/**/dokumente/ und akten/_unsortiert/ ins Archiv übernehmen (Quellen bleiben)"),
    ("dokumente dubletten", _P + "dokumente_dubletten_command:DokumenteDublettenCommand",
     "dasselbe Papier in zwei Dateien: Fassungen zeigen, suchen, verknüpfen, trennen (nichts wird gelöscht)"),
]
