@echo off
chcp 65001 >nul
title GBF 自動刷本
cd /d "C:\Users\aRSir\Documents\deepseek-harness\default-workspace\gbf-auto"
"C:\Users\aRSir\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" "C:\Users\aRSir\Documents\deepseek-harness\default-workspace\gbf-auto\gbf_auto.py"
echo.
pause