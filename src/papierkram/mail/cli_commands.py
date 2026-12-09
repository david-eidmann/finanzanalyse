"""Commands of the mail module beyond the pre-registered index/search/extract (docs/modules.md)."""

_C = "papierkram.mail.commands"

COMMANDS = [
    ("mail extract", f"{_C}.mail_extract_command:MailExtractCommand",
     "Mails als .eml und/oder ihre Anhänge (mit JSON daneben) nach inbox/mail/<ID>/ schreiben"),
    ("mail show", f"{_C}.mail_show_command:MailShowCommand", "eine Mail lesbar anzeigen"),
    ("mail status", f"{_C}.mail_status_command:MailStatusCommand", "Umfang des Mail-Index je Konto"),
    ("mail checked", f"{_C}.mail_checked_command:MailCheckedCommand",
     "Mails als geprüft vermerken (für 'mail search --new' und /mails)"),
    ("mail entwurf speichern", f"{_C}.mail_entwurf_speichern_command:MailEntwurfSpeichernCommand",
     "Mailentwurf in Thunderbirds Entwurfsordner speichern (Verfassen-Fenster, nichts gesendet) und ins Entwurfsbuch; "
     "meldet alte Entwürfe im Ordner"),
    ("mail entwurf stand", f"{_C}.mail_entwurf_stand_command:MailEntwurfStandCommand",
     "Zustand eines Entwurfs: unverändert, von Gunnar bearbeitet, gesendet, nicht gefunden (nur geänderte Sätze)"),
    ("mail entwurf liste", f"{_C}.mail_entwurf_liste_command:MailEntwurfListeCommand",
     "das Entwurfsbuch mit dem Zustand der letzten Prüfung, dazu alte Entwürfe im Entwurfsordner"),
]
