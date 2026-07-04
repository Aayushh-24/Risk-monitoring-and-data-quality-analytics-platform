@echo off
REM ============================================================
REM  Risk Monitoring & Data Quality Platform -- launcher
REM  Runs the dashboard using the isolated .venv created by
REM  setup_env.bat. Double-click this file (or run it from a
REM  terminal) any time you want to start the app.
REM ============================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    echo.
    echo No virtual environment found. Running setup first...
    call setup_env.bat
)

call .venv\Scripts\activate.bat
streamlit run dashboard\app.py
