# LR-Tags AI Stock Assistant

A professional-grade automation suite for Adobe Lightroom and standalone JPEG workflows. It uses Gemini AI to automatically generate keywords and descriptions, detect editorial content, and upload photos to Shutterstock and Adobe Stock.

## 🚀 Key Features

* **AI Vision Intelligence:** Uses Google's **Gemini Flash** models to generate 45 high-quality keywords and a concise description.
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
1. Open the main project folder (the one that contains `SETUP_PLUGIN.bat`).
2. Double-click `SETUP_PLUGIN.bat`.

#### **macOS**
1. Open the **Terminal** app.
2. Type `cd ` (with a space) and drag the main project folder (the one that contains `setup_mac.sh`) into the terminal window, then hit **Enter**.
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
5. Open the folder where you saved this plugin (the folder named `LRTags.lrplugin`).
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
The scripts try these models in order. If one is overloaded (`503`), rate-limited (`429`), no longer available (`404`) or doesn't answer within 90 seconds, the next one is used automatically:

1. `gemini-flash-lite-latest` (always Google's newest Flash-Lite model, usually the fastest)
2. `gemini-2.5-flash-lite`
3. `gemini-3.6-flash` (bigger and slower)
4. `gemini-flash-latest` (always Google's newest Flash model, bigger and slower)

* **Check your availability:** Open a terminal in the `LRTags.lrplugin` folder and run `python list_models.py`. This script will list every model name that your specific API key is authorized to use.

### Understanding Rate Limits
The Gemini Free Tier has specific limits. If one model's limit is exceeded, the scripts move on to the next model. A photo fails with a `429 RESOURCE_EXHAUSTED` error only if no model is left to try.

* **Verify your Quota:** Visit your [AI Studio Rate Limits](https://aistudio.google.com/app/plan_and_billing). 
* **RPM (Requests Per Minute):** Our scripts use a 13-second delay to stay under the 5 RPM limit.
* **RPD (Requests Per Day):** Limits vary by region but usually allow for 20–100 images per day.
* **Switching Models:** To use a different model, or to put a bigger one first, edit the `MODELS` list at the top of `tagger.py`. Lightroom exports and batch tagging both use this list.

---

## 📖 How to Use

### 1. Lightroom Integration
   * In Lightroom, go to **File > Plug-in Manager**.
   * Click **Add** and select `LRTags.lrplugin`.
   * **Mac Users:** If the plugin cannot find Python, type `which python3` in Terminal and paste that path into the **Python Path** field in the Plug-in Manager.
   * **When are the tags ready?** Lightroom saves the JPEGs first and tags them afterwards. An "AI Tagging Finished" message appears when tagging is done and lists any photos that were not tagged.

### 2. Stock Tagger (Windows app)
A window for tagging exported JPEGs before you sell them on stock sites. It combines three kinds of tags and also writes a title and a description:

* **Your tags:** the location and any free text, added to every photo in the list.
* **AI tags:** what Gemini sees in the photo.
* **Theme tags:** ideas such as *Leadership*, added only to photos they fit. A lion can get "leader"; a small bird gets nothing.
* **Buyer phrases:** short phrases a buyer could type, such as "cheetah cubs hunting". Set how many per photo, or 0 for none.
* **Popular search words:** paste words that sell for you or that buyers search for often (from your stock site's sales pages, for example). The AI adds only the ones that fit each photo.

The AI is told to describe only what the photo shows: no general facts about the species, no pattern words such as "cheetah print", and no words that fit every photo, such as "photography" or "horizontal".

**Start it:** double-click `run_app.bat` in the main project folder. The first start installs the libraries and can take a few minutes. It uses the same `vision_key.txt` as the plugin (see Step 3 above), unless you enter another key with **Gemini key...**.

1. Add a folder or files, or drag them into the window. Untick photos you don't want to tag.
2. Type the location and your tags, and tick the themes. You can save these settings as a preset.
3. Press **Start tagging**. Each photo is saved as soon as it is done.
4. Select a photo to check or correct its title, description and keywords, then press **Save changes**.

**Check tags you already have:** tick the photos and press **Review tags**. Gemini lists the keywords that look wrong (with a reason), the ones that are missing, and spelling mistakes in the title and description. The photos are not changed. Select a photo to see the suggestions, press **Use suggestions** and then **Save changes**. **Copy keywords** copies the keyword list, ready to paste on a stock site, for example to fix photos you have already uploaded.

**Spelling:** before tagging or saving, the app checks the tags you typed and asks about words that look misspelt, such as "cheeta". Choose **Keep them** for names that are right; it will not ask about them again.

**Change tags on many photos at once:** tick the photos and press **Edit tags on ticked photos**. You can replace a tag (for example "Masai Mara" with "Amboseli"), add tags or remove them. The other tags stay as they are, and Gemini is not used.

Good to know:

* **Tag one place at a time.** The location is added to every photo in the list. If the AI recognises a landmark, a note asks you to check the location, but it does not notice every mistake.
* **Photos that already have tags:** when you press **Start tagging**, the app asks whether to replace their tags, add to them or skip those photos.
* Only the tags in the JPEG change. The picture itself and your Lightroom catalog stay the same.
* Check the keywords before you upload, especially for Getty/iStock, where you cannot change them after a photo is accepted.
* **Privacy:** Gemini receives a small copy of each photo. On Google's free plan, Google may use what you send to improve its products. On the paid plan it does not.

**Make an installer** for people without Python: install [Inno Setup](https://jrsoftware.org/isinfo.php), then run this in the main project folder. It creates `dist\StockTagger-Setup-<version>.exe`. Change the version in `stock_tagger/version.py` first.

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

To run the tests: `pip install -r stock_tagger/requirements.txt -r tests/requirements.txt`, then `python -m unittest discover tests`.

### 3. Batch Tagging (Terminal/CMD)
Use this to tag entire folders of existing photos at once. Photos that already have keywords are skipped unless you add `--force`.

Open a terminal in the `LRTags.lrplugin` folder and run:

```bash
# Windows
python add_tags_to_existing_photo.py --path "<path to your export>"

# macOS
python3 add_tags_to_existing_photo.py --path "<path to your export>"
```

**Windows shortcut:** `run_script.ps1` in the main project folder installs the required libraries in a virtual environment and then runs the batch tagger. Open PowerShell in the main project folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_script.ps1 -Path "<path to your export>"
```
If you leave out `-Path`, it asks for the folder. Add `-Force` to redo photos that already have keywords.

### 4. Uploading to Stock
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
