#!/bin/bash
# Work in the folder this file is in, wherever it was started from
cd "$(dirname "$0")" || exit 1
KEY_FILE="LRTags.lrplugin/vision_key.txt"

echo "------------------------------------------"
echo "   LRTags: AI Lightroom Plugin Setup (Mac)"
echo "------------------------------------------"

# 1. Check for Python 3
if ! command -v python3 &> /dev/null
then
    echo "[!] Error: python3 is not installed."
    echo "Please download it from https://www.python.org/downloads/"
    exit 1
fi

# 2. Upgrade pip and install dependencies
echo "[+] Installing/Updating dependencies..."
python3 -m pip install --upgrade pip
if ! python3 -m pip install -r requirements.txt; then
    echo "[!] Error: could not install the libraries. See the messages above."
    exit 1
fi

# 3. Put the API key file where the plugin reads it
if [ ! -f "$KEY_FILE" ]; then
    if [ -f "vision_key.txt" ]; then
        # Older versions of this script created it in the wrong folder
        echo "[+] Moving vision_key.txt to $KEY_FILE..."
        mv "vision_key.txt" "$KEY_FILE"
    else
        echo "[+] Creating $KEY_FILE placeholder..."
        echo "PASTE_YOUR_API_KEY_HERE" > "$KEY_FILE"
    fi
fi

echo ""
echo "------------------------------------------"
echo "SETUP COMPLETE!"
echo "1. Paste your Gemini API key into '$KEY_FILE'"
echo "2. Add the plugin to Lightroom via File > Plug-in Manager"
echo "------------------------------------------"
