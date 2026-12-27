@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Radar.ps1" -Edition public
if errorlevel 1 pause
