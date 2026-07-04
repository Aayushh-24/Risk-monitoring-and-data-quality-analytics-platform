@echo off
REM ============================================================
REM  Risk Monitoring & Data Quality Platform -- isolated setup
REM  Creates a dedicated virtual environment in .venv so this
REM  project's dependencies never touch your global Python
REM  install (and never affect other projects like fastapi/
REM  numba/opencv-based ones).
REM ============================================================

cd /d "%~dp0"

echo.
echo === Creating virtual environment in .venv ===
python -m venv .venv

if not exist ".venv\Scripts\activate.bat" (
    echo.
    echo ERROR: venv creation failed. Make sure Python is installed and on PATH.
    pause
    exit /b 1
)

echo.
echo === Activating virtual environment ===
call .venv\Scripts\activate.bat

echo.
echo === Upgrading pip ===
python -m pip install --upgrade pip

echo.
echo === Installing project dependencies (isolated, won't touch global packages) ===
pip install -r requirements.txt

echo.
echo ============================================================
echo  Setup complete.
echo  From now on, run run_dashboard.bat to launch the app --
echo  it will automatically use this isolated environment.
echo ============================================================
pause
