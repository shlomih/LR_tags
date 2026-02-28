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
    * Rename it exactly: `vision_key.txt` (Make sure it doesn't end in `.txt.txt`).
5.  Open that file, paste your API key inside, and **Save**.

> **Note on File Location:** The file must sit in the same folder as `Info.lua` and `tagger.py`. 
> Path example: `C:\YourFolder\LR-Tags.lrplugin\vision_key.txt`

### 4. Setup in Lightroom
1.  Open Lightroom Classic.
2.  Go to **File > Plug-in Manager**.
3.  Click **Add** (bottom left) and select the `LR-Tags.lrplugin` folder.
4.  In the settings, ensure your **Python Path** is filled in (e.g., `C:\Users\Name\AppData\Local\Programs\Python\Python314\python.exe`).
5.  Click **"Test Python Connection"** to make sure everything is green!

---

## 📸 How to Use

### Method A: While Exporting (Recommended)
1.  Select the photos you want to send to Shutterstock.
2.  Click **Export**.
3.  At the very top of the window, change **"Export To:"** to **"LR Tags — AI Tagger"**.
4.  Set your File Settings to **JPEG**.
5.  Click **Export**. The AI will now process your images and save the tags to both the JPEGs and your Catalog.

### Method B: Tagging Old Exports (Standalone)
If you have a folder of JPEGs you already exported, you can tag them without re-exporting.
1.  Open the Command Prompt (`cmd`).
2.  Type the following (replacing the path with your actual folder):
    ```bash
    python add_tags_to_existing_photo.py --path "C:\Photos\MyExistingExports"
    ```

---

## 🛠️ Troubleshooting
* **Tags not appearing in Lightroom?** Click on a different photo and then click back to the original one. This forces Lightroom to "refresh" the metadata view.
* **The script didn't run?** Check the end of your `tagger.py` or `add_tags_to_existing_photo.py` file. It must have these two lines at the very bottom:
    ```python
    if __name__ == "__main__":
        main()
    ```
* **Error about "iptcinfo3"?** Make sure you ran the `pip install` command in Step 2. This is what allows the script to write tags for Shutterstock.
