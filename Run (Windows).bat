@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found.
    echo Please run "Install Photo Face Fixer (Windows).bat" first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" "app\face_fixer.py" %*
if errorlevel 1 pause
