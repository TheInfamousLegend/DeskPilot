@echo off
title DeskPilot Launcher
cd /d "%~dp0"

REM Find Python (prefer py launcher, fall back to python)
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo.
    echo   Python is not installed on this computer yet.
    echo   Please install Python 3.10+ from https://www.python.org/downloads/
    echo   (Check the box that says "Add python.exe to PATH" during setup.)
    echo.
    start "" "https://www.python.org/downloads/"
    pause
    exit /b 1
)

REM First-time setup: create a private Python folder (.venv)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo   Setting up DeskPilot for the first time... (takes about 30-60 seconds)
    echo.
    %PY% -m venv .venv
    if errorlevel 1 (
        echo   Could not set up DeskPilot. Try installing Python 3.10+ from python.org.
        pause
        exit /b 1
    )
)

REM Install dependencies once (or again if requirements.txt changes)
set "MARKER=.venv\.deskpilot_deps_ok"
if not exist "%MARKER%" (
    echo   Installing DeskPilot components...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo   Installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
    echo ok>"%MARKER%"
)

REM Launch without keeping a black terminal window open
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
) else (
    ".venv\Scripts\python.exe" main.py
)
