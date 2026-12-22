@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please run the regular launcher once first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install "pyinstaller>=6.8,<7"
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm --onedir --windowed --name RaidDesk --add-data "uia.ps1;." --collect-all tesserocr --add-data "tessdata;tessdata" --add-data "profiles\layout.json;profiles" --add-data "raids.json;." raid_desk.py
if errorlevel 1 goto fail
echo Built dist\RaidDesk\RaidDesk.exe. Keep the entire RaidDesk folder.
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
