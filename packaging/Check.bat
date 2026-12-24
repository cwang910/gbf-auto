@echo off
setlocal
cd /d "%~dp0"
set "TCL_LIBRARY=%CD%\python\tcl\tcl8.6"
set "TK_LIBRARY=%CD%\python\tcl\tk8.6"
"python\python.exe" -E -s -B -X utf8 app\check_local.py
if errorlevel 1 (
    echo One or more components could not be loaded.
) else (
    echo Checks completed. No game inputs were sent.
)
pause
