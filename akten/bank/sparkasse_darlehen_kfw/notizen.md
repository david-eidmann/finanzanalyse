# KfW-Darlehen Effizienzhaus 261 über die Sparkasse

Stand: 02.12.2026. **Status: aktiv** (Darlehen wird getilgt).

## Konto
- Im Programm: Konto „Darlehen“ (Bank Sparkasse, Art `loan`). Buchungen importiert vom 02.01.2024 bis 30.10.2026,
  letzter Import 27.11.2026.
- KfW-Programm 261 (Wohngebäude-Kredit, Effizienzhaus) über die Sparkasse als Hausbank, für die Sanierung
  Groß-Umstädter Str. 20. Antrag 09.10.2023, erster Abruf mit Auszahlung zum 02.01.2024.
- Abruffrist verlängert, Tilgung in monatlichen Annuitäten ab 31.05.2025 (`be2634c7`, 13.11.2024).
- KfW-Tilgungszuschuss mit Wertstellung 30.10.2027 angekündigt; danach endet das Darlehen laut geändertem
  Tilgungsplan am 30.12.2031 (`913facfd`, 30.09.2026).

## Belege (der Akte zugeordnet)
- `4ed47f99` Antrag KfW-Kredit (09.10.2023), `6750ed14` Finanzierungsangebot (09.10.2023),
  `15fb988b` erster Abruf (21.12.2023), `be2634c7` Verlängerung Abruffrist mit Tilgungsplan (13.11.2024),
  `913facfd` Tilgungszuschuss und geänderter Tilgungsplan (30.09.2026).

## Offen
- [ ] Der unterschriebene Darlehensvertrag selbst liegt nicht im Archiv.
- [ ] Die monatliche Rate (Umbuchung vom Girokonto) hängt nicht an dieser Akte: die Zuordnung braucht einen
      `[[zahlungsempfaenger]]` mit der IBAN des Darlehenskontos (Gläubiger-ID, Mandat und ein brauchbarer Name fehlen
      der Umbuchung). Seit 03.12.2026 steht die Kontonummer in `vertragsnummer`; die IBAN bleibt außerhalb des Repos,
      solange Gunnar nichts anderes entscheidet. Bis dahin meldet `akten missing` die Rate als „ohne Akte“.
