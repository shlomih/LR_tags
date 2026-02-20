import sys
import os
import json
import traceback
import time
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

PROMPT = f"""Analyse this photo carefully and return a JSON object:
"keywords": a list of exactly {NUM_KEYWORDS} specific keywords for Shutterstock. 
"description": a single concise sentence describing the photo.
Do not return anything except the JSON."""


def write_metadata_to_jpeg(file_path, keywords, description):
  try:
    # Load the JPEG's IPTC data
    info = IPTCInfo(file_path, force=True)

    # Set Keywords (Shutterstock)
    info['keywords'] = keywords

    # Set Caption/Description
    info['caption/abstract'] = description

    # Save changes (overwrites the original)
    info.save()

    # iptcinfo3 creates a backup file with ~ at the end, let's remove it
    backup_file = file_path + "~"
    if os.path.exists(backup_file):
      os.remove(backup_file)

    return True
  except Exception as e:
    print(f"Metadata Write Error: {e}")
    return False


def call_gemini(temp_image_path, api_key):
  client = genai.Client(api_key=api_key)
  for attempt in range(3):
    try:
      response = client.models.generate_content(
        model=MODEL, contents=[Image.open(temp_image_path), PROMPT]
      )
      text = response.text
      if "```json" in text:
        text = text.split("```json")[1].split("```")[0]
      return text.strip()
    except Exception as e:
      if "429" in str(e) and attempt < 2:
        time.sleep(20)
        continue
      raise e


def main():
  if len(sys.argv) < 3: sys.exit(1)

  image_path = sys.argv[1]  # This is the exported JPEG
  output_path = sys.argv[2]

  script_dir = Path(__file__).parent
  key_file = script_dir / "vision_key.txt"
  api_key = key_file.read_text(encoding="utf-8").strip() if key_file.exists() else None

  try:
    # 1. Analyze a resized version
    img = Image.open(image_path)
    img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
    temp_thumb = Path(image_path).parent / "temp_analyze.jpg"
    img.save(temp_thumb, "JPEG")

    raw_result = call_gemini(temp_thumb, api_key)
    result = json.loads(raw_result)

    # 2. Write tags to the ACTUAL Exported JPEG (The Target)
    write_metadata_to_jpeg(image_path, result['keywords'], result['description'])

    # 3. Write JSON for Lightroom (The Source update)
    Path(output_path).write_text(json.dumps(result), encoding="utf-8")

    if temp_thumb.exists(): temp_thumb.unlink()
    print(f"Success: Tags embedded in JPEG and JSON created.")

  except Exception as e:
    Path(output_path).write_text(json.dumps({"error": str(e)}))

if __name__ == "__main__":
    main()
