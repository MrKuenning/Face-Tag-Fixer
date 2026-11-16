@echo off
setlocal
cd /d "%~dp0.."
set "ROOT_DIR=%CD%"

echo ============================================
echo  Building Photo Face Fixer EXE
echo ============================================

set "PYTHON_EXE=python"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m PyInstaller --version >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=.venv\Scripts\python.exe"
    ) else (
        python -m PyInstaller --version >nul 2>&1
        if errorlevel 1 (
            set "PYTHON_EXE=.venv\Scripts\python.exe"
        )
    )
)

for /f "tokens=2 delims==" %%V in ('findstr /r "^__version__" "app\version.py"') do set "APP_VERSION=%%V"
set "APP_VERSION=%APP_VERSION: =%"
set "APP_VERSION=%APP_VERSION:"=%"
if "%APP_VERSION%"=="" (
    echo Failed to read version from app\version.py.
    pause
    exit /b 1
)

set "EXE_NAME=Photo Face Fixer v%APP_VERSION%"
echo Target: releases\%EXE_NAME%.exe

"%PYTHON_EXE%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo PyInstaller not found. Installing PyInstaller...
    "%PYTHON_EXE%" -m pip install pyinstaller
    if errorlevel 1 (
        echo Failed to install PyInstaller.
        pause
        exit /b 1
    )
)

if not exist "releases" mkdir "releases"

echo Running PyInstaller...
if exist "C:\Exiftool\exiftool.exe" (
    if exist "C:\Exiftool\exiftool_files" (
        echo Bundling C:\Exiftool\exiftool.exe and exiftool_files...
        "%PYTHON_EXE%" -m PyInstaller ^
            --noconfirm ^
            --clean ^
            --onefile ^
            --windowed ^
            --distpath "%ROOT_DIR%\releases" ^
            --workpath "%ROOT_DIR%\build" ^
            --specpath "%ROOT_DIR%\build" ^
            --paths "%ROOT_DIR%\app" ^
            --name "%EXE_NAME%" ^
            --icon "%ROOT_DIR%\assets\app_icon.ico" ^
            --add-data "%ROOT_DIR%\assets\app_icon.ico;assets" ^
            --add-data "C:\Exiftool\exiftool.exe;exiftool" ^
            --add-data "C:\Exiftool\exiftool_files;exiftool\exiftool_files" ^
            "%ROOT_DIR%\app\face_fixer.py"
    ) else (
        echo Bundling C:\Exiftool\exiftool.exe...
        "%PYTHON_EXE%" -m PyInstaller ^
            --noconfirm ^
            --clean ^
            --onefile ^
            --windowed ^
            --distpath "%ROOT_DIR%\releases" ^
            --workpath "%ROOT_DIR%\build" ^
            --specpath "%ROOT_DIR%\build" ^
            --paths "%ROOT_DIR%\app" ^
            --name "%EXE_NAME%" ^
            --icon "%ROOT_DIR%\assets\app_icon.ico" ^
            --add-data "%ROOT_DIR%\assets\app_icon.ico;assets" ^
            --add-data "C:\Exiftool\exiftool.exe;exiftool" ^
            "%ROOT_DIR%\app\face_fixer.py"
    )
) else (
    echo Note: C:\Exiftool\exiftool.exe not found; EXE will prompt to install via winget on target PC.
    "%PYTHON_EXE%" -m PyInstaller ^
        --noconfirm ^
        --clean ^
        --onefile ^
        --windowed ^
        --distpath "%ROOT_DIR%\releases" ^
        --workpath "%ROOT_DIR%\build" ^
        --specpath "%ROOT_DIR%\build" ^
        --paths "%ROOT_DIR%\app" ^
        --name "%EXE_NAME%" ^
        --icon "%ROOT_DIR%\assets\app_icon.ico" ^
        --add-data "%ROOT_DIR%\assets\app_icon.ico;assets" ^
        "%ROOT_DIR%\app\face_fixer.py"
)

if errorlevel 1 (
    echo.
    echo Build failed!
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build complete: releases\%EXE_NAME%.exe
echo ============================================
pause
