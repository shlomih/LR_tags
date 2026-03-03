# LR-Tags AI Stock Assistant

A professional-grade automation suite for Adobe Lightroom and standalone JPEG workflows. It uses Gemini AI to automatically generate keywords and descriptions, detect editorial content, and upload photos to Shutterstock and Adobe Stock.

## 🚀 Key Features

* **AI Vision Intelligence:** Uses Gemini 2.0/2.5 Flash to generate 45 high-quality keywords and a concise description.
* **Editorial Detection:** Automatically identifies brand logos, trademarks, and landmarks, marking files as `[Editorial]`.
* **Quality Control Pre-Check:** Analyzes photos for technical flaws (blur, noise, sensor dust) and warns you.
* **Multi-Language Support:** Generate metadata in **English, Hebrew, Spanish, or German**.
* **Smart Quota Management:** Built-in delays to stay within Gemini Free Tier limits (5 RPM / 20 RPD).

---

## 🛠️ Setup & Installation

### Step 1: Install Python
If you don't have Python, follow these steps:
1. Visit [Python.org](https://www.python.org/downloads/windows/).
2. Download the latest installer for Windows.
3. **CRITICAL:** During the installation process, check the box that says **"Add Python to PATH"**. This allows the script to run from any folder.
4. Click "Install Now".

### Step 2: Run Setup
Double-click `SETUP_PLUGIN.bat`. This script detects your current folder and installs the necessary libraries (`google-genai`, `Pillow`, `iptcinfo3`).

### Step 3: Get your Google Gemini API Key
To get a free key:
1. Log in to [Google AI Studio](https://aistudio.google.com/).
2. Click **"Get API key"** on the left sidebar.
3. Click **"Create API key in new project"**.
4. **Copy the Key:** Copy the long string of characters.
5. **Paste the Key:** Open `LRTags.lrplugin/vision_key.txt` and paste only that string into the file. Save and close.

### Step 4: Configure Adobe Lightroom
1. Open Lightroom Classic.
2. Go to **File > Plug-in Manager**.
3. Click **Add** and select the `LRTags.lrplugin` folder.
4. Go to the **Export** dialog. Under **Post-Processing**, select "LR-Tags" to enable AI tagging on every export.

---

## 🔍 Tools & Utilities

### Model Configuration & Verification
[cite_start]By default, this suite is configured to use **Gemini 2.5 Flash** or **Gemini 2.0 Flash**. These models provide the best balance of speed and image recognition accuracy for stock photography.

1.  **Check your availability:** Run `python list_models.py` in your terminal. [cite_start]This script will list every model name that your specific API key is authorized to use.
2.  **Verify your Quota:** Visit your [AI Studio Rate Limits](https://aistudio.google.com/app/plan_and_billing). 
    * [cite_start]**RPM (Requests Per Minute):** Our scripts use a 13-second delay to stay under a 5 RPM limit[cite: 23].
    * **RPD (Requests Per Day):** The free tier typically allows 20-50 images per day. If you hit this limit, the script will show a `429 Resource Exhausted` error.
3.  [cite_start]**Switching Models:** If you find you have access to a newer model (e.g., `gemini-3.0-flash`), open `tagger.py` or `add_tags_to_existing_photo.py` and update the `MODEL` variable at the top.

---

## 📖 How to Use

### 1. Batch Tagging Existing Photos
```bash
# Skips already tagged photos to save your daily quota
python add_tags_to_existing_photo.py --path "G:\Your\Photos\Path"
```

---

## 🤝 Credits
This project was created by **Shlomi** with help of **Gemini**, an AI collaborator from Google. 
* **Shlomi:** Project lead, workflow architect.
* **Gemini:** Code, logic optimization, and documentation.
* 
