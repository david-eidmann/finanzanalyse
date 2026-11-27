"""Commands of the documents module beyond the pre-registered akten sync/list/add (docs/modules.md)."""

COMMANDS = [
    ("akten new", "finanzanalyse.documents.commands.akten_new_command:AktenNewCommand",
     "neue Akte anlegen: Ordner, dokumente/, akte.toml-Vorlage, notizen.md"),
]
