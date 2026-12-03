# Geschäftskonto Staudengärtnerei (Raiffeisen-Volksbank Miltenberg)

Stand: 02.12.2026. **Status: aktiv.**

## Konto
- Geschäftskonto der Staudengärtnerei, Kontoinhaber laut Eröffnungsmails Gunnar;
  eröffnet 24.08.2023 (`57da7b88`, `62ab4614`). Das Kartenterminal der Gärtnerei läuft seit 01.09.2023 über
  dieses Konto (Terminal- und Kartenakzeptanzverträge sind eigene Verträge, nicht diese Akte).
- **Nicht im Programm**: keine Bankdateien importiert. Lebenszeichen nur über das Sparkassen-Girokonto:
  „Privatentnahme“-Überweisungen von diesem Konto, zuletzt am 24.11.2026.

## Belege (der Akte zugeordnet)
- `57da7b88` (25.08.2023), `62ab4614` (30.08.2023, Kontoanlagebestätigung im Anhang).

## Entscheidung (Gunnar, 03.12.2026)
- Das Konto **soll ins Programm** (Umsätze importieren).
- Die Unterlagen dieses Kontos werden **unvollständig bleiben** (Gunnars Hinweis); fehlende Papiere sind hier kein
  offener Punkt.

## Offen
- [ ] Import: das Programm liest heute nur Sparkasse- und Consorsbank-Dateien (`docs/banking.md` „Formate“,
      `src/papierkram/banking/importer_catalog.py`). Für dieses Konto braucht es zuerst ein Importformat für den
      Umsatzexport der Volksbank/Raiffeisenbank (CSV aus dem Online-Banking, ungefiltert, möglichst langer Zeitraum);
      erst dann legt der erste Import das Konto im Programm an.
