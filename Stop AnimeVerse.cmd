@echo off
REM Double-click to stop AnimeVerse Intelligence if it is still running in the background.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop.ps1"
pause
