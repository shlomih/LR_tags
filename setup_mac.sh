#!/bin/bash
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
python3 -m pip install google-genai Pillow iptcinfo3 tqdm

# 3. Create placeholder for API key if it doesn't exist
if [ ! -f "vision_key.txt" ]; then
    echo "[+] Creating vision_key.txt placeholder..."
    touch vision_key.txt
    echo "PASTE_YOUR_API_KEY_HERE" > vision_key.txt
fi

echo ""
echo "------------------------------------------"
echo "SETUP COMPLETE!"
echo "1. Paste your Gemini API key into 'vision_key.txt'"
echo "2. Add the plugin to Lightroom via File > Plug-in Manager"
echo "------------------------------------------"
