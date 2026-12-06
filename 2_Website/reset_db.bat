@echo off
cd /d %~dp0
title MedStock AI - Reset database
echo.
echo   This rebuilds the database with the Kaggle pharma sales data (8 drug groups)
echo   and trains the AI models. Stock changes, dispensing and requests are deleted.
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
python reset_db.py
echo.
echo   Now start the site with run.bat, then run set_passwords.bat again
echo   (after a reset all users go back to the default password).
pause
