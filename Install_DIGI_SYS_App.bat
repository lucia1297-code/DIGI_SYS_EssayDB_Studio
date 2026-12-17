@echo off
setlocal EnableExtensions
title DIGI_SYS EssayDB Studio - App Installer

set "INSTALL_DIR=D:\DIGI_SYS_EssayDB_Studio"
if not exist "D:\" set "INSTALL_DIR=%LOCALAPPDATA%\DIGI_SYS_EssayDB_Studio"

echo ========================================================
echo   DIGI_SYS EssayDB Studio - Desktop App Installer
echo ========================================================
echo Install folder: %INSTALL_DIR%
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

set "RAW_BASE=https://raw.githubusercontent.com/lucia1297-code/DIGI_SYS_EssayDB_Studio/main"

echo.
echo [1/3] Downloading latest app files from GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$files = @('index.html','DIGI_SYS_Local_Server.py','Launch_DIGI_SYS_App.vbs','manifest.webmanifest','sw.js','icon.svg','Start_DIGI_SYS_Studio_Local.bat','VERSION','update_manifest.json','app.ico','icon-192.png','icon-512.png'); " ^
  "foreach ($f in $files) { " ^
  "  try { Invoke-WebRequest -UseBasicParsing -Uri ('%RAW_BASE%/' + $f) -OutFile ('%INSTALL_DIR%\' + $f) -ErrorAction Stop; Write-Host ('  OK: ' + $f) } " ^
  "  catch { if (Test-Path ('%~dp0' + $f)) { Copy-Item ('%~dp0' + $f) ('%INSTALL_DIR%\' + $f) -Force; Write-Host ('  LOCAL: ' + $f) } } " ^
  "}"

if exist "%INSTALL_DIR%\index.html" copy /y "%INSTALL_DIR%\index.html" "%INSTALL_DIR%\DIGI_SYS_EssayDB_Studio.html" >nul

echo.
echo [2/3] Creating Desktop and Start Menu app shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell; " ^
  "$targets = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs')); " ^
  "foreach ($dir in $targets) { " ^
  "  $lnk = $ws.CreateShortcut((Join-Path $dir 'DIGI_SYS EssayDB Studio.lnk')); " ^
  "  $lnk.TargetPath = 'wscript.exe'; " ^
  "  $lnk.Arguments = '"%INSTALL_DIR%\Launch_DIGI_SYS_App.vbs"'; " ^
  "  $lnk.WorkingDirectory = '%INSTALL_DIR%'; " ^
  "  $lnk.Description = 'DIGI_SYS EssayDB Studio Desktop App'; " ^
  "  $lnk.IconLocation = '%INSTALL_DIR%\app.ico,0'; " ^
  "  $lnk.Save(); " ^
  "}"

echo.
echo [3/3] Launching DIGI_SYS EssayDB Studio App...
start "" wscript.exe "%INSTALL_DIR%\Launch_DIGI_SYS_App.vbs"
echo.
echo Done! Desktop and Start Menu shortcuts have been created.
timeout /t 3 >nul
