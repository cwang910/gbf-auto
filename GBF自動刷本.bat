@echo off
chcp 65001 >nul
title GBF 自動刷本
cd /d "%~dp0"

for %%F in ("gbf_auto.py" "uia.ps1" "ref_turn1.png") do (
  if not exist "%%~F" (
    echo Missing file: %%~F
    pause
    exit /b 1
  )
)

set "PYCMD="
if exist ".venv\Scripts\python.exe" set "PYCMD=.venv\Scripts\python.exe"
if not defined PYCMD (
  where py >nul 2>nul
  if not errorlevel 1 set "PYCMD=py -3"
)
if not defined PYCMD (
  where python >nul 2>nul
  if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
  echo Python 3 was not found. Install it and add it to PATH.
  pause
  exit /b 1
)

%PYCMD% -c "import numpy, PIL" >nul 2>nul
if errorlevel 1 (
  echo Missing dependencies. Run: python -m pip install Pillow numpy
  pause
  exit /b 1
)

%PYCMD% "gbf_auto.py"
echo.
pause
