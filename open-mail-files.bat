@echo off
chcp 65001 >nul
cd /d "%~dp0"
python scripts\sync_mail_files.py --open
if errorlevel 1 pause
