@echo off
setlocal
cd /d "%~dp0"
title LocalDrop V1 Setup

echo.
echo  ======================================
echo          LOCALDROP V1 - WINDOWS
echo  ======================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    where py >nul 2>nul
    if %errorlevel%==0 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo.
        echo Could not create the environment. Install Python 3 and enable "Add Python to PATH".
        pause
        exit /b 1
    )
)

echo [2/3] Checking and installing dependencies if needed...
".venv\Scripts\python.exe" -c "import flask, qrcode, PyQt5" >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Dependency installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
) else (
    echo Dependencies are already installed.
)

echo [3/3] Launching LocalDrop...
".venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo LocalDrop closed with an error.
    pause
)
endlocal
