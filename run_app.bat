@echo off
setlocal
title Stock Tagger
rem Opens the Stock Tagger window. The first start installs what it needs.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [+] First start: creating a virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [!] ERROR: Could not create it. Is Python installed and in PATH?
        pause
        exit /b 1
    )
)

rem Install again only when the list of libraries has changed
fc /b "stock_tagger\requirements.txt" ".venv\stock_tagger_installed.txt" >nul 2>&1
if errorlevel 1 (
    echo [+] Installing libraries. This can take a few minutes...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "stock_tagger\requirements.txt"
    if errorlevel 1 (
        echo [!] ERROR: Could not install the libraries. See the messages above.
        pause
        exit /b 1
    )
    copy /y "stock_tagger\requirements.txt" ".venv\stock_tagger_installed.txt" >nul
)

start "" ".venv\Scripts\pythonw.exe" "stock_tagger\app.py" %*
