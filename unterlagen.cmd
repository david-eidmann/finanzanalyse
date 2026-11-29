@echo off
rem Unterlagen im Browser ansehen: startet "finanz ui" aus diesem Repo (Verknuepfung: finanz ui --verknuepfung).
rem Das Fenster schliessen oder Strg+C beendet die Seite.
cd /d "%~dp0"
".venv\Scripts\finanz.exe" ui %*
if errorlevel 1 pause
