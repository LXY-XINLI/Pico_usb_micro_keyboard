@echo off
rem ============================================================
rem Start the RP2040 macro keyboard GUI.
rem Optional: run.bat --port COM6
rem ============================================================
cd /d "%~dp0host"
python macro_keyboard.py %*
if errorlevel 1 pause
