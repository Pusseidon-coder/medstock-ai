@echo off
cd /d %~dp0
title MedStock AI
set PY=python
where python >nul 2>nul || set PY="%USERPROFILE%\anaconda3\python.exe"
if not exist .venv (
  echo Creating Python environment, first run only...
  %PY% -m venv .venv
)
call .venv\Scripts\activate
pip install -q -r requirements.txt
echo.
set /p MYSQL_PASSWORD=Type your MySQL root password and press Enter: 
cls
echo.
echo   MedStock AI is running:  http://localhost:5000
echo   Logins (password 1234): pharmacist / warehouse / manager
echo   Keep this window open. Close it to stop the site.
echo.
start "" http://localhost:5000
python app.py
pause
