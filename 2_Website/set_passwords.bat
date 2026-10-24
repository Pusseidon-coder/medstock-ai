@echo off
cd /d %~dp0
title MedStock AI - Set role passwords
if not exist .venv (
  echo Run run.bat once first.
  pause
  goto :eof
)
call .venv\Scripts\activate
set /p MYSQL_PASSWORD=Type your MySQL root password and press Enter:
cls
echo.
echo   Set a password for each role:
echo     Hospital Manager  - ends with %%
echo     Pharmacist        - ends with ^&
echo     Warehouse Officer - ends with $
echo     Max 8 characters
echo.
python set_passwords.py
echo.
pause
