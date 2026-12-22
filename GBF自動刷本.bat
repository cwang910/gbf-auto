@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\RaidDesk\RaidDesk.exe" (
  start "" "dist\RaidDesk\RaidDesk.exe"
  exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import numpy, PIL, tkinter, tesserocr" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" prepare_ocr.py
if errorlevel 1 goto fail
".venv\Scripts\python.exe" raid_desk.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Raid Desk could not start. Check Python 3.10+ with Tk and the messages above.
pause
exit /b 1
