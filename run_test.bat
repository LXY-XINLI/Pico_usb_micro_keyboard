@echo off
rem ============================================================
rem Start the 10-second HID delay test.
rem Click 1/2/3, then switch to Notepad within 10 seconds.
rem ============================================================
cd /d "%~dp0host"
python rp2040_gui.py %*
if errorlevel 1 pause
