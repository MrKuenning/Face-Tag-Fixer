@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo  Installing Photo Face Fixer (Windows)
echo ============================================

set "PYTHON_CMD="
where python >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=python"
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py -3"
    )
)

if "%PYTHON_CMD%"=="" (
    echo Error: Python 3.10+ was not found on PATH.
    echo Please install Python from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo Virtual environment .venv already exists.
)

echo Upgrading pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo Warning: Failed to upgrade pip; continuing...
)

echo Installing dependencies from app\requirements.txt...
".venv\Scripts\python.exe" -m pip install -r "app\requirements.txt"
if errorlevel 1 (
    echo Failed to install Python dependencies.
    pause
    exit /b 1
)

echo.
set "EXIFTOOL_FOUND=0"
if exist "C:\Exiftool\exiftool.exe" set "EXIFTOOL_FOUND=1"
if exist "C:\Program Files\ExifTool\exiftool.exe" set "EXIFTOOL_FOUND=1"
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\exiftool.exe" set "EXIFTOOL_FOUND=1"
where exiftool >nul 2>&1
if not errorlevel 1 set "EXIFTOOL_FOUND=1"

if "%EXIFTOOL_FOUND%"=="0" (
    echo Note: ExifTool was not detected on this PC.
    echo You can install it via winget:
    echo   winget install OliverBetz.ExifTool
    echo Or download it from https://exiftool.org/
    echo ^(Photo Face Fixer can also prompt to install it on first run.^)
) else (
    echo ExifTool detected.
)

echo.
echo ============================================
echo  Installation complete!
echo  Run "Run Photo Face Fixer (Windows).bat" to start.
echo ============================================
pause
