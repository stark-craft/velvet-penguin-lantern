@echo off
setlocal EnableExtensions
set "PYTHON=C:\TechAXis_Worker\python_embed\python.exe"
if not exist "%PYTHON%" (
    echo [ERROR] Worker embedded Python missing.
    pause
    exit /b 1
)
"%PYTHON%" -B -u "%~dp0legacy_landing.py" --bind 107.109.202.178 --port 80
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
