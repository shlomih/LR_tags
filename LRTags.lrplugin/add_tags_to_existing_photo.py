import sys
import os
import json
import time
import argparse
from pathlib import Path
from google import genai
from PIL import Image
from iptcinfo3 import IPTCInfo
import logging

# Silence noisy metadata logs
logging.getLogger('iptcinfo').setLevel(logging.ERROR)

MODEL = "gemini-2.5-flash"
NUM_KEYWORDS = 45
RESIZE_MAX_PX = 1024

PROMPT = f"""Analyse this photo carefully and return a JSON object:
"keywords": a list of exactly {NUM_KEYWORDS} specific keywords for Shutterstock. 
"description": a single concise sentence describing the photo.
Do not return anything except the JSON."""


def write_metadata(file_path, keywords, description):
  """Writes IPTC keywords and caption to the JPEG file."""
  try:
    info = IPTCInfo(file_path, force=True)
    info['keywords'] = keywords
    info['caption/abstract'] = description
    info.save()
    # Clean up the backup file created by iptcinfo3
    if os.path.exists(str(file_path) + "~"):
      os.remove(str(file_path) + "~")
    return True
  except Exception as e:
    print(f"  [!] Metadata error for {file_path.name}: {e}")
    return False


def process_image(image_path, client):
  """Handles the AI analysis and metadata writing for one image."""
  print(f"Processing: {image_path.name}...")
  try:
    # 1. Prepare temp thumbnail for AI
    img = Image.open(image_path)
    img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
    temp_thumb = image_path.parent / f"temp_eval_{image_path.name}"
    img.save(temp_thumb, "JPEG")

    # 2. Get AI Tags
    response = client.models.generate_content(
      model=MODEL, contents=[Image.open(temp_thumb), PROMPT]
    )

    text = response.text
    if "```json" in text:
      text = text.split("```json")[1].split("```")[0]
    data = json.loads(text.strip())

    # 3. Write to File
    if write_metadata(image_path, data['keywords'], data['description']):
      print(f"  [+] Success: Added {len(data['keywords'])} keywords.")

    # Cleanup
    if temp_thumb.exists():
      temp_thumb.unlink()

  except Exception as e:
    print(f"  [!] Failed {image_path.name}: {e}")


def main():
  parser = argparse.ArgumentParser(description="AI Tagging for existing JPEGs")
  parser.add_argument("--path", required=True, help="Path to a JPG file or a directory of JPGs")
  args = parser.parse_args()

  # Load API Key (expects vision_key.txt in the same folder)
  script_dir = Path(__file__).parent
  key_file = script_dir / "vision_key.txt"
  if not key_file.exists():
    print("Error: vision_key.txt not found.")
    return

  api_key = key_file.read_text(encoding="utf-8").strip()
  client = genai.Client(api_key=api_key)

  input_path = Path(args.path)

  if input_path.is_file():
    if input_path.suffix.lower() in ['.jpg', '.jpeg']:
      process_image(input_path, client)
    else:
      print("Target file is not a JPEG.")

  elif input_path.is_dir():
    files = list(input_path.glob("*.jpg")) + list(input_path.glob("*.jpeg"))
    print(f"Found {len(files)} JPEGs in directory.")
    for img_file in files:
      process_image(img_file, client)
      time.sleep(2)  # Brief pause to manage API rate limits
  else:
    print("Invalid path.")


if __name__ == "__main__":
  main()
