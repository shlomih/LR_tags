@echo off
setlocal
title LR-Tags Setup Tool
echo ======================================================
echo   LR-Tags AI Tagger - Initial Setup [cite: 96]
echo ======================================================
echo.

:: Check if Python is installed [cite: 97]
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] ERROR: Python is not installed or not in PATH. [cite: 97]
    echo Please download it from python.org and check "Add Python to PATH". [cite: 97]
    pause
    exit /b
)

echo [+] Python detected. [cite: 97]
echo [+] Installing required libraries...
echo.

:: Install necessary libraries for tagging and large file uploads
pip install --upgrade google-genai Pillow iptcinfo3 requests requests-toolbelt

echo.
echo ======================================================
:: Dynamically uses the current directory (%CD%) instead of a hard-coded path
echo   CHECKING FILES IN: %CD%
echo ======================================================

:: Check for core plugin files [cite: 99]
if exist "LRTags.lrplugin\vision_key.txt" (
    echo [OK] vision_key.txt found in plugin folder. [cite: 99]
) else (
    echo [!] MISSING: vision_key.txt not found in LRTags.lrplugin\ [cite: 99]
)

:: Check for Shutterstock credentials [cite: 99]
if exist "shutterstock_credentials.txt" (
    echo [OK] shutterstock_credentials.txt found. [cite: 99]
) else (
    echo [!] MISSING: shutterstock_credentials.txt [cite: 99]
)

:: Check for Adobe credentials [cite: 99]
if exist "adobe_credentials.txt" (
    echo [OK] adobe_credentials.txt found. [cite: 99]
) else (
    echo [!] MISSING: adobe_credentials.txt [cite: 99]
)

echo.
echo ======================================================
echo   SETUP COMPLETE!
echo ======================================================
echo  Next Steps:
echo  1. Ensure your Google API Key is in 'LRTags.lrplugin\vision_key.txt'.
echo  2. Ensure Shutterstock Email/Pass are in 'shutterstock_credentials.txt'. [cite: 101]
echo  3. Ensure Adobe FTP User/Pass are in 'adobe_credentials.txt'. [cite: 101]
echo.
pause [cite: 102]
