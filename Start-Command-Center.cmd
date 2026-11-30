@echo off
cd /d "%~dp0"
py -3.11 operator_panel.py --open
if errorlevel 1 pause
