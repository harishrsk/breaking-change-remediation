@echo off
title RemediateAI Dashboard Bootstrapper
echo ===================================================
echo   Starting RemediateAI Dashboard Setup & Server...
echo ===================================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in your PATH.
    echo Please install Python 3.10+ from https://python.org and try again.
    pause
    exit /b 1
)

:: Install dependencies
echo [1/2] Installing/updating dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies. Please check your internet connection.
    pause
    exit /b 1
)

echo.
echo [2/2] Launching server...
echo.
echo Dashboard will open automatically in your browser shortly...
echo Press Ctrl+C in this window to stop the server.
echo.

:: Run app
python app.py

pause
