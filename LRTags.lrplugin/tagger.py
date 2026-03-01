import sys
import os
import json
import time
from pathlib import Path
from google import genai
from PIL import Image
from iptcinfo3 import IPTCInfo
import logging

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
    info = IPTCInfo(file_path, force=True)
    info['keywords'] = keywords
    info['caption/abstract'] = description
    info.save()
    if os.path.exists(file_path + "~"):
      os.remove(file_path + "~")
    return True
  except Exception:
    return False


def main():
  if len(sys.argv) < 3: sys.exit(1)

  image_path = sys.argv[1]
  output_path = sys.argv[2]
  # Get category from Lightroom (Wildlife, Sports, or None)
  category = sys.argv[3].lower() if len(sys.argv) > 3 else "none"

  script_dir = Path(__file__).parent
  key_file = script_dir / "vision_key.txt"
  api_key = key_file.read_text(encoding="utf-8").strip() if key_file.exists() else ""

  client = genai.Client(api_key=api_key)

  try:
    # 1. Resize for AI
    img = Image.open(image_path)
    img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
    temp_thumb = Path(image_path).parent / "temp_eval.jpg"
    img.save(temp_thumb, "JPEG")

    # 2. Call AI
    response = client.models.generate_content(
      model=MODEL, contents=[Image.open(temp_thumb), PROMPT]
    )
    text = response.text
    if "```json" in text:
      text = text.split("```json")[1].split("```")[0]
    result = json.loads(text.strip())

    # 3. Add Custom Category Tags
    if category == "wildlife":
      result['keywords'].extend(["expeditions", "nature", "wilderness"])
    elif category == "sports":
      result['keywords'].extend(["action", "competition", "athlete"])

    # 4. Write to JPEG (Target)
    write_metadata_to_jpeg(image_path, result['keywords'], result['description'])

    # 5. Save results for Lightroom (Source)
    Path(output_path).write_text(json.dumps(result), encoding="utf-8")

    if temp_thumb.exists(): temp_thumb.unlink()

  except Exception as e:
    print(f"Error: {e}")


if __name__ == "__main__":
  main()
