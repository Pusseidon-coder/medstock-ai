@echo off
cd /d %~dp0
title MedStock AI - System tests
echo.
echo   This runs the full system test suite against MySQL.
echo   It RESETS the medstock_ai database to the original data
echo   (stock changes, dispensing and requests are deleted; role passwords go back to the default).
echo   Close the website window first.
echo.
set /p OK=Type Y and press Enter to continue:
if /i not "%OK%"=="Y" goto :eof
if not exist .venv (
  echo Run run.bat once first.
  pause
  goto :eof
)
call .venv\Scripts\activate
set /p MYSQL_PASSWORD=Type your MySQL root password and press Enter:
cls
echo.
python ..\tests\test_system.py
echo.
echo   Results are also saved in tests\test_results.json
pause
