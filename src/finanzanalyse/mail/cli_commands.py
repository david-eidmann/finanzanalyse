"""Commands of the mail module beyond the pre-registered index/search/extract (docs/modules.md)."""

_C = "finanzanalyse.mail.commands"

COMMANDS = [
    ("mail extract", f"{_C}.mail_extract_command:MailExtractCommand",
     "Mails als .eml und/oder ihre Anhänge (mit JSON daneben) nach inbox/mail/<ID>/ schreiben"),
    ("mail show", f"{_C}.mail_show_command:MailShowCommand", "eine Mail lesbar anzeigen"),
    ("mail status", f"{_C}.mail_status_command:MailStatusCommand", "Umfang des Mail-Index je Konto"),
    ("mail checked", f"{_C}.mail_checked_command:MailCheckedCommand",
     "Mails als geprüft vermerken (für 'mail search --new' und /mails)"),
]
