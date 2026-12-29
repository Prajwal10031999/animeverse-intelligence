@echo off
REM Double-click to run all tests, including live checks against the real data sources.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\test.ps1" -Live
echo.
pause
