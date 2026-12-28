@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv 2>nul
  if errorlevel 1 (
    py -3 -m venv .venv 2>nul
    if errorlevel 1 (
      python -m venv .venv
      if errorlevel 1 goto :failed
    )
  )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :failed
set DEMO_MODE=1
set DEMO_PRICE_PAISE=650000
set DB_PATH=gold.sqlite3
echo.
echo GoldFlow is a simulated assessment application. No real funds are transferred.
echo Open http://127.0.0.1:8000 in your browser when startup completes.
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
goto :eof
:failed
echo Setup failed. Install Python 3.12 and check the dependency installation output.
pause
exit /b 1
