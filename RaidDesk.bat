@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\RaidDesk\RaidDesk.exe" (
  start "" "dist\RaidDesk\RaidDesk.exe"
  exit /b 0
)
set "CHECK=import sys, struct, tkinter; assert sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8"
if not exist ".raid-venv\Scripts\python.exe" (
  call :make_env
  if errorlevel 1 goto fail
)
".raid-venv\Scripts\python.exe" -c "%CHECK%"
if errorlevel 1 goto fail
".raid-venv\Scripts\python.exe" -c "import numpy, PIL, tkinter, tesserocr" >nul 2>nul
if errorlevel 1 (
  ".raid-venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
".raid-venv\Scripts\python.exe" prepare_ocr.py
if errorlevel 1 goto fail
".raid-venv\Scripts\python.exe" raid_desk.py
if errorlevel 1 goto fail
exit /b 0
:make_env
py -3.12 -c "%CHECK%" >nul 2>nul
if not errorlevel 1 (
  py -3.12 -m venv .raid-venv
  exit /b
)
python -c "%CHECK%" >nul 2>nul
if errorlevel 1 exit /b 1
python -m venv .raid-venv
exit /b
:fail
echo Raid Desk could not start. Check Python 3.12 x64 with Tk and the messages above.
pause
exit /b 1
