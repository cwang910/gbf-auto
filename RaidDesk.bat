@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\RaidDesk\RaidDesk.exe" (
  start "" "dist\RaidDesk\RaidDesk.exe"
  exit /b 0
)
if not exist ".raid-venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .raid-venv
  ) else (
    py -3.12 -m venv .raid-venv
  )
  if errorlevel 1 goto fail
)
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
:fail
echo Raid Desk could not start. Check Python 3.12 x64 with Tk and the messages above.
pause
exit /b 1
