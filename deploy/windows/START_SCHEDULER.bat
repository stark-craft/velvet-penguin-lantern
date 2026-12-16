@echo off
setlocal EnableExtensions
set "ROOT=%~dp0"
set "PYTHON=%ROOT%python_embed\python.exe"
set "BACKEND=%ROOT%backend"
set "PYTHONUNBUFFERED=1"
set "PYTHONUTF8=1"
if not exist "%PYTHON%" (
    echo [ERROR] Embedded Python missing.
    exit /b 1
)
if not exist "%BACKEND%\.env" (
    echo [ERROR] Worker .env missing.
    exit /b 1
)
if not exist "%BACKEND%\news_scrapper\scheduler_worker.py" (
    echo [ERROR] Worker entry point missing.
    exit /b 1
)
cd /d "%BACKEND%" || exit /b 1
if "%~1"=="" (
    "%PYTHON%" -B -m news_scrapper.scheduler_worker --run
) else (
    "%PYTHON%" -B -m news_scrapper.scheduler_worker %*
)
set "RC=%ERRORLEVEL%"
if "%~1"=="" if not "%RC%"=="0" (
    echo [ERROR] Worker exited with code %RC%. Review the output before retrying.
    pause
)
exit /b %RC%
