@echo off
setlocal
title LR-Tags Setup Tool
rem Work in the folder this file is in, wherever it was started from
cd /d "%~dp0"
echo ======================================================
echo   LR-Tags AI Tagger - Initial Setup
echo ======================================================
echo.

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] ERROR: Python not found in PATH.
    pause
    exit /b 1
)

echo [+] Installing required libraries...
python -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo [!] ERROR: Could not install the libraries. See the messages above.
    pause
    exit /b 1
)

echo.
echo ======================================================
echo   CHECKING PROJECT STRUCTURE IN: %CD%
echo ======================================================

if exist "LRTags.lrplugin\vision_key.txt" (
    echo [OK] API Key file found.
) else (
    echo [!] MISSING: LRTags.lrplugin\vision_key.txt
    echo     Create it and paste in your Gemini API key. See Step 3 in README.md.
)

for %%F in (tagger.py json.lua add_tags_to_existing_photo.py) do (
    if not exist "LRTags.lrplugin\%%F" echo [!] MISSING: LRTags.lrplugin\%%F
)

echo.
echo ======================================================
echo   SETUP COMPLETE!
echo ======================================================
pause
