# 📸 LR Tags — AI Tagger for Lightroom & Shutterstock

This tool uses the Gemini AI model to automatically generate 45 specific keywords and a professional description for your photos. 

**It does two things at once:**
1.  **Target Update:** It "bakes" the tags directly into your exported JPEGs so Shutterstock and Adobe Stock can read them automatically.
2.  **Source Update:** It saves those same tags into your original photo inside the Lightroom Catalog so your library stays organized.

---

## 🚀 Quick Start Guide (Non-Developers)

### 1. Install Python
* Go to [python.org/downloads](https://www.python.org/downloads/) and download the latest version for Windows.
* **IMPORTANT:** During installation, you **MUST** check the box that says **"Add Python to PATH"**. If you skip this, the plugin will not work.

### 2. Install the "Brains" (Dependencies)
You need to install three small tools that allow the script to talk to the AI and write metadata.
1.  Open your **Start Menu**, type `cmd`, and press Enter.
2.  Copy and paste the following line into the black window and press Enter:
    ```bash
    pip install google-genai Pillow iptcinfo3
    ```

### 3. Setup Your Google AI Key
1.  Go to [Google AI Studio](https://aistudio.google.com/) and sign in with your Google account.
2.  Click **"Get API Key"** and copy the long code provided.
3.  Open the folder where you saved this plugin (the folder named `LR-Tags.lrplugin`).
4.  **Create a new file** inside that folder:
    * Right-click in the empty space -> **New** -> **Text Document**.
    * Rename it exactly: `vision_key.txt` ((Make sure it doesn't end in `.txt.txt`).
5.  Open that file, paste your API key inside, and **Save**.

> **File Location:** The file must be in the same folder as `tagger.py`.
> Example: `C:\Plugins\LR-Tags.lrplugin\vision_key.txt`

### 4. Setup in Lightroom
1.  Open Lightroom Classic.
2.  Go to **File > Plug-in Manager**.
3.  Click **Add** (bottom left) and select the `LR-Tags.lrplugin` folder.
4.  **Category Setup:** In the settings panel, you can choose a "Default Category" (e.g., **Wildlife** or **Sports**). This adds specific tags like "expeditions" to your photos alongside the AI tags.
5.  Check your **Python Path** and click **"Test Python Connection"**.

### 5. Uploading to Shutterstock & Adobe Stock
Once your photos are exported and tagged, you can upload them to both platforms simultaneously.

1. **Setup Credentials:**
   * Create `shutterstock_credentials.txt` (Email and Password).
   * Create `adobe_credentials.txt` (FTP Username and Password from Adobe Contributor portal).
2. **Run the Uploader:**
   ```bash
   python upload_to_stock.py --path "C:\Your\Export\Folder"

---

## 📸 How to Use

### Method A: While Exporting (Recommended)
1.  Select your photos in Lightroom and click **Export**.
2.  At the very top of the window, change **"Export To:"** to **"LR Tags — AI Tagger"**.
3.  Ensure your File Settings are set to **JPEG**.
4.  Click **Export**. The AI will generate tags, add your category keywords (like "expeditions"), and save them to both the JPEG and your RAW file.

### Method B: Tagging Existing Photos (Standalone)
If you have a folder of JPEGs you already exported, you can tag them without re-exporting using the manual tool:
1.  Open the Command Prompt (`cmd`).
2.  Type the following command (replace the path with your actual folder path):
    ```bash
    python add_tags_to_existing_photo.py --path "C:\Path\To\Your\Photos"
    ```

---

## 🛠️ Troubleshooting
* **Tags not appearing?** Click on a different photo and then back to the original one to force Lightroom to refresh the sidebar.
* **Wrong Category?** You can change the "Default Category" at any time in the **Plug-in Manager**.
* **IPTC Error?** If you see files ending in `~` in your folder, the script usually deletes them automatically. These are just temporary backups; if they remain, you can delete them.
* **Script doesn't run?** Ensure the file is named exactly `add_tags_to_existing_photo.py` and is located in the plugin folder.
