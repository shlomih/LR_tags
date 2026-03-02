@echo off
title LR-Tags Setup Tool
echo ======================================================
echo   LR-Tags AI Tagger - Initial Setup
echo ======================================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] ERROR: Python is not installed or not in PATH.
    echo Please download it from python.org and check "Add Python to PATH".
    pause
    exit /b
)

echo [+] Python detected.
echo [+] Installing required libraries...
echo.

:: Install necessary libraries for tagging and large file uploads
pip install google-genai Pillow iptcinfo3 requests requests-toolbelt

echo.
echo ======================================================
echo   CHECKING FILES IN: C:\Users\osnat\Documents\Shlomi\LR_tags
echo ======================================================

:: Check for core plugin files
if exist "LRTags.lrplugin\vision_key.txt" (
    echo [OK] vision_key.txt found in plugin folder.
) else (
    echo [!] MISSING: vision_key.txt not found in LRTags.lrplugin\
)

:: Check for Shutterstock credentials
if exist "shutterstock_credentials.txt" (
    echo [OK] shutterstock_credentials.txt found.
) else (
    echo [!] MISSING: shutterstock_credentials.txt
)

:: Check for Adobe credentials
if exist "adobe_credentials.txt" (
    echo [OK] adobe_credentials.txt found.
) else (
    echo [!] MISSING: adobe_credentials.txt
)

echo.
echo ======================================================
echo   SETUP COMPLETE!
echo ======================================================
echo  Next Steps:
echo  1. Ensure your Google API Key is in 'LRTags.lrplugin\vision_key.txt'.
echo  2. Ensure Shutterstock Email/Pass are in 'shutterstock_credentials.txt'.
echo  3. Ensure Adobe FTP User/Pass are in 'adobe_credentials.txt'.
echo.
pause
