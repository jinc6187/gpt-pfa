@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo   PFA Closed-Loop Workbench v4.0
echo ================================================
python --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python 3 is not installed or not in PATH.
  pause
  exit /b 1
)
python -c "import PySide6" >nul 2>&1
if errorlevel 1 (
  echo [INFO] Installing PySide6...
  python -m pip install PySide6
  if errorlevel 1 (
    echo [ERROR] PySide6 installation failed.
    pause
    exit /b 1
  )
)
if not exist reports mkdir reports
python pfa_workbench_v4.py --db pfa_workbench_v4.db --kb pfa_kb_expanded.json --out-dir reports
if errorlevel 1 (
  echo.
  echo [ERROR] Application exited with an error.
  pause
)
