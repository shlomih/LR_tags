# LR-Tags AI Stock Assistant

A professional-grade automation suite for Adobe Lightroom and standalone JPEG workflows. It uses Gemini AI to automatically generate keywords and descriptions, detect editorial content, and upload photos to Shutterstock and Adobe Stock.

## 🚀 Key Features

* **AI Vision Intelligence:** Uses **Gemini 2.5 Flash** to generate 45 high-quality keywords and a concise description.
* **Editorial Detection:** Automatically identifies brand logos, trademarks, and landmarks.
* **Progress Tracking:** Real-time progress bars for batch tagging and uploading.
* **Multi-Language Support:** Generate metadata in **English, Hebrew, Spanish, or German**.
* **Smart Quota Management:** Built-in 13-second delays to stay within Gemini Free Tier limits (5 RPM).

---

## 🛠️ Setup & Installation

### Step 1: Install Python
* **Windows:** Download the installer from [Python.org](https://www.python.org/downloads/windows/). **CRITICAL:** Check the box **"Add Python to PATH"** during installation.
* **macOS:** Python 3 is often pre-installed. Open Terminal and type `python3 --version`. If not found, download it from [Python.org](https://www.python.org/downloads/macos/).

### Step 2: Run Setup
Choose the instructions for your operating system:

#### **Windows**
1. Open the plugin folder.
2. Double-click `SETUP_PLUGIN.bat`.

#### **macOS**
1. Open the **Terminal** app.
2. Type `cd ` (with a space) and drag the plugin folder into the terminal window, then hit **Enter**.
3. Run these commands to give permission and install libraries:
   ```bash
   chmod +x setup_mac.sh
   ./setup_mac.sh
   ```

### Step 3: Get your Google Gemini API Key
To get a free key:
1. Log in to [Google AI Studio](https://aistudio.google.com/).
2. Click **"Get API key"** on the left sidebar.
3. Click **"Create API key in new project"**.
4. **Copy the Key:** Copy the long string of characters.
5. Open the folder where you saved this plugin (the folder named `LR-Tags.lrplugin`).
6.  **Create a new file** inside that folder:
    * Right-click in the empty space -> **New** -> **Text Document**.
    * Rename it exactly: `vision_key.txt` (Make sure it doesn't end in `.txt.txt`).
7.   **Paste the Key:** Open `LRTags.lrplugin/vision_key.txt` and paste only that string into the file. Save and close.


### Step 4: Configure Adobe Lightroom
1. Open Lightroom Classic.
2. Go to **File > Plug-in Manager**.
3. Click **Add** and select the `LRTags.lrplugin` folder.
4. Go to the **Export** dialog. Under **Post-Processing**, select "LR-Tags" to enable AI tagging on every export.
5. **Category Setup:** In the settings panel, you can choose a "Default Category" (e.g., **Wildlife** or **Sports**). This adds specific tags like "expeditions" to your photos alongside the AI tags.

---

## 🔍 Configuration & Quotas

### Model Selection
This suite is strictly configured to use **Gemini 2.5 Flash** (Primary) and **Gemini 2.5 Flash Lite** (Backup). These models provide superior recognition for stock photography. Note: Gemini 1.5 and 2.0 models are not supported in this version.

* **Check your availability:** Run `python list_models.py` in your terminal. This script will list every model name that your specific API key is authorized to use.

### Understanding Rate Limits
The Gemini Free Tier has specific limits. If exceeded, you will see a `429 RESOURCE_EXHAUSTED` error.

* **Verify your Quota:** Visit your [AI Studio Rate Limits](https://aistudio.google.com/app/plan_and_billing). 
* **RPM (Requests Per Minute):** Our scripts use a 13-second delay to stay under the 5 RPM limit.
* **RPD (Requests Per Day):** Limits vary by region but usually allow for 20–100 images per day.
* **Switching Models:** If you find you have access to a newer model (e.g., `gemini-3.0-flash`), open `tagger.py` or `add_tags_to_existing_photo.py` and update the `MODEL` variable at the top.

---

## 📖 How to Use

### 1. Lightroom Integration
   * In Lightroom, go to **File > Plug-in Manager**.
   * Click **Add** and select `LRTags.lrplugin`.
   * **Mac Users:** If the plugin cannot find Python, type `which python3` in Terminal and paste that path into the **Python Path** field in the Plug-in Manager.

### 2. Batch Tagging (Terminal/CMD)
Use this to tag entire folders of existing photos at once:

```bash
# Windows
python add_tags_to_existing_photo.py --path "C:\Photos\Alaska"

# macOS
python3 add_tags_to_existing_photo.py --path "/Users/Name/Photos/Alaska"
```
### 3. Uploading to Stock
Once your photos are tagged, you can upload them to Shutterstock and Adobe Stock simultaneously using the FTP utility.

#### A. Prepare Credential Files
For the script to log in automatically, you must create two text files in the same folder as the script:
1. shutterstock_credentials.txt
2. adobe_credentials.txt
Example for shutterstock_credentials.txt:
```Plaintext
your_email@example.com
your_secure_ftp_password
```

#### B. Run the Upload Script
Open your terminal or command prompt and use the following command structure:
```bash
# Upload a specific folder to both platforms
python upload_to_stock.py --path "C:\Photos\Export" --to both

# Upload to only one specific platform
python upload_to_stock.py --path "C:\Photos\Export" --to shutterstock
```

#### Key Parameters:

* --path: The full path to the folder containing your JPEGs.

* --to: Choose shutterstock, adobe, or both (default is both).

* --force: By default, the script skips photos that have no keywords. Use --force if you want to upload anyway.

---

## ☕ Support the Project

**"If this plugin has saved you hours of manual tagging and helped streamline your stock photography workflow, consider buying me a coffee. Your support directly helps cover the API costs and the development time required to keep these AI tools updated and free for everyone."**

Your contributions make a real difference in keeping this project alive and evolving!

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/shlomi.photography)
[![PayPal](https://img.shields.io/badge/PayPal-004595?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/shlomiphotography)

---


## 📩 Contact & Support
For feedback, bug reports, or feature requests, feel free to reach out:
* **Email:** [shlomi.photography@gmail.com](mailto:shlomi.photography@gmail.com)

---

## 🤝 Credits
This project was created by **Shlomi** with help of **Gemini**, an AI collaborator from Google. 
