@echo off
rem Link-scrubber one-click setup for Windows.
rem This file only starts deploy\windows\setup-wizard.ps1, a plain-text script you can read first.
rem It runs as you (no administrator rights) and asks before installing anything.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\windows\setup-wizard.ps1"
echo.
pause
