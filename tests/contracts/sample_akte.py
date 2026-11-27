"""An invented akte.toml (nothing here is real: provider, numbers, IBAN are made up; the IBAN is the
public example IBAN with a valid check digit)."""

SAMPLE_TOML = """\
titel = "Hausrat Beispielstraße"
anbieter = "Beispiel Versicherung AG"
art = "hausrat"
vertragsnummer = "HR-0000-1111"
status = "aktiv"
notizen = "notizen.md"

[laufzeit]
beginn = 2022-04-01
dauer = "12 Monate"
verlaengerung = "12 Monate"
kuendigungsfrist = "3 Monate"

[zahlung]
intervall = "jährlich"

[[zahlungsempfaenger]]
name_muster = "beispiel vers"
iban = "DE89 3704 0044 0532 0130 00"
glaeubiger_id = "DE98ZZZ09999999999"

[[beitrag]]
ab = 2022-04-01
betrag = "100,00"
festgesetzt = 2022-03-20
quelle = "2022-03-20_police_hausrat.pdf"

[[beitrag]]
ab = 2025-04-01
betrag = "120,00"
festgesetzt = 2025-02-15
quelle = "2025-02-15_rechnung_beitrag-2025.pdf"

[[beitrag]]
ab = 2025-04-01
betrag = "130,50"
festgesetzt = 2025-05-01
notiz = "Nachberechnung"

[[termin]]
datum = 2026-12-15
art = "sonderkuendigung"
text = "Sonderkündigung nach Beitragserhöhung"
quelle = "2026-11-15_schreiben_beitragserhoehung.pdf"
"""
