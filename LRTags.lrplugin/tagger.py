import sys
import os
import json
from pathlib import Path
from google import genai
from PIL import Image
from iptcinfo3 import IPTCInfo
import logging

# Disable iptcinfo3's noisy logging
logging.getLogger('iptcinfo').setLevel(logging.ERROR)

MODEL = "gemini-2.5-flash"
NUM_KEYWORDS = 45
RESIZE_MAX_PX = 1024

# Category Mapping for Shutterstock & Adobe Stock
# These tags are placed at the BEGINNING of the list to ensure
# the platforms auto-select the right category.
CATEGORY_EXTRAS = {
    "wildlife": {
        "tags": ["Wildlife", "Nature", "Animals", "Expedition", "Wilderness"],
        "subject": "Nature / Wildlife"
    },
    "sports": {
        "tags": ["Sports", "Action", "Competition", "Athlete", "Recreation"],
        "subject": "Sports / Action"
    }
}

PROMPT = f"""Analyse this photo carefully and return a JSON object:
"keywords": a list of exactly {NUM_KEYWORDS} specific keywords for Shutterstock and Adobe Stock. 
"description": a single concise sentence describing the photo.
Do not return anything except the JSON."""

def write_metadata_to_jpeg(file_path, keywords, description, category_name):
    try:
        # Load the JPEG's IPTC data
        info = IPTCInfo(file_path, force=True)

        # 1. Set Keywords
        info['keywords'] = keywords

        # 2. Set Caption/Description (Adobe calls this 'Title')
        info['caption/abstract'] = description

        # 3. Set 'Subject Reference' - Adobe Stock often uses this for auto-categorization
        if category_name in CATEGORY_EXTRAS:
            info['subject reference'] = CATEGORY_EXTRAS[category_name]['subject']

        # Save changes
        info.save()

        # Remove the backup file created by iptcinfo3
        backup_file = file_path + "~"
        if os.path.exists(backup_file):
            os.remove(backup_file)

        return True
    except Exception as e:
        print(f"Metadata Write Error: {e}")
        return False

def main():
    if len(sys.argv) < 3:
        print("Usage: python tagger.py <image_path> <output_path> <category>")
        sys.exit(1)

    image_path = sys.argv[1]
    output_path = sys.argv[2]
    # Get category from Lightroom (wildlife, sports, or none)
    category_name = sys.argv[3].lower() if len(sys.argv) > 3 else "none"

    script_dir = Path(__file__).parent
    key_file = script_dir / "vision_key.txt"
    api_key = key_file.read_text(encoding="utf-8").strip() if key_file.exists() else None

    client = genai.Client(api_key=api_key)

    try:
        # 1. Analyze a resized version for the AI
        img = Image.open(image_path)
        img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
        temp_thumb = Path(image_path).parent / "temp_analyze.jpg"
        img.save(temp_thumb, "JPEG")

        # 2. Call AI
        response = client.models.generate_content(
            model=MODEL, contents=[Image.open(temp_thumb), PROMPT]
        )
        text = response.text
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        result = json.loads(text.strip())

        # 3. Inject Category-Specific Keywords
        # We put these at the start (index 0) because Adobe Stock
        # uses the first 5 keywords to decide the category.
        if category_name in CATEGORY_EXTRAS:
            extra_tags = CATEGORY_EXTRAS[category_name]['tags']
            # Remove duplicates if AI already found them, then add to front
            filtered_keywords = [k for k in result['keywords'] if k.capitalize() not in extra_tags]
            result['keywords'] = extra_tags + filtered_keywords

        # 4. Write tags to the ACTUAL Exported JPEG (The Target)
        write_metadata_to_jpeg(image_path, result['keywords'], result['description'], category_name)

        # 5. Save results for Lightroom to read (The Source)
        Path(output_path).write_text(json.dumps(result), encoding="utf-8")

        if temp_thumb.exists():
            temp_thumb.unlink()

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
