@echo off
setlocal
title LR-Tags Setup Tool
echo ======================================================
echo   LR-Tags AI Tagger - Initial Setup
echo ======================================================
echo.

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] ERROR: Python not found in PATH.
    pause
    exit /b
)

echo [+] Installing required libraries...
pip install --upgrade google-genai Pillow iptcinfo3 requests requests-toolbelt

echo.
echo ======================================================
echo   CHECKING PROJECT STRUCTURE IN: %CD%
echo ======================================================

if exist "LRTags.lrplugin\vision_key.txt" (
    echo [OK] API Key file found.
) else (
    echo [!] MISSING: LRTags.lrplugin\vision_key.txt
)

if not exist "LRTags.lrplugin\json.lua" echo [!] MISSING: json.lua
if not exist "add_tags_to_existing_photo.py" echo [!] MISSING: Batch script.

echo.
echo ======================================================
echo   SETUP COMPLETE!
echo ======================================================
pause
