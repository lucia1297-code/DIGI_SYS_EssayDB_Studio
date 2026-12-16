@echo off
cd /d "%~dp0"
if exist ".git" (
  echo Checking GitHub for latest updates...
  git pull origin main >nul 2>&1
)
python "%~dp0DIGI_SYS_Local_Server.py"
if errorlevel 1 (
  start "" "%~dp0index.html"
)
