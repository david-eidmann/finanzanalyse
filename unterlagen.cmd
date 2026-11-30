@echo off
rem Unterlagen im Browser ansehen: startet "papierkram ui" aus diesem Repo (Verknuepfung: papierkram ui --verknuepfung).
rem Das Fenster schliessen oder Strg+C beendet die Seite.
cd /d "%~dp0"
".venv\Scripts\papierkram.exe" ui %*
if errorlevel 1 pause
