import sys
import os
import json
import time
import argparse
from pathlib import Path
from google import genai
from google.genai import errors
from PIL import Image
from iptcinfo3 import IPTCInfo
import logging

# Silence noisy metadata logs
logging.getLogger('iptcinfo').setLevel(logging.ERROR)

# --- Configuration ---
PRIMARY_MODEL = "gemini-2.5-flash"
BACKUP_MODEL = "gemini-2.0-flash"  # Automatic fallback model
NUM_KEYWORDS = 45
RESIZE_MAX_PX = 1024

PROMPT = f"""Analyse this photo carefully and return a JSON object:
"keywords": a list of exactly {NUM_KEYWORDS} specific keywords for Shutterstock. 
"description": a single concise sentence describing the photo.
Do not return anything except the JSON."""


def has_existing_tags(image_path):
  """Checks if the file already has IPTC keywords."""
  try:
    info = IPTCInfo(image_path, force=True)
    return len(info['keywords']) > 0
  except Exception:
    return False


def write_metadata(file_path, keywords, description):
  """Writes IPTC keywords and caption to the JPEG file."""
  try:
    info = IPTCInfo(file_path, force=True)
    info['keywords'] = keywords
    info['caption/abstract'] = description
    info.save()
    if os.path.exists(str(file_path) + "~"):
      os.remove(str(file_path) + "~")
    return True
  except Exception as e:
    print(f"    [!] Metadata error for {file_path.name}: {e}")
    return False


def process_image(image_path, client, force=False, model_to_use=PRIMARY_MODEL):
  """Handles the AI analysis and metadata writing with fallback logic."""
  if not force and has_existing_tags(image_path):
    print(f"Skipping: {image_path.name} (Tags already exist).")
    return "skipped"

  print(f"Processing: {image_path.name} using {model_to_use}...")
  try:
    img = Image.open(image_path)
    img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
    temp_thumb = image_path.parent / f"temp_eval_{image_path.name}"
    img.save(temp_thumb, "JPEG")

    response = client.models.generate_content(
      model=model_to_use, contents=[Image.open(temp_thumb), PROMPT]
    )

    text = response.text
    if "```json" in text:
      text = text.split("```json")[1].split("```")[0]
    data = json.loads(text.strip())

    if write_metadata(image_path, data['keywords'], data['description']):
      print(f"    [+] Success: Added {len(data['keywords'])} keywords.")

    if temp_thumb.exists():
      temp_thumb.unlink()
    return "success"

  except errors.ClientError as e:
    if "429" in str(e) and model_to_use == PRIMARY_MODEL:
      print(f"    [!] Primary model limit reached. Switching to {BACKUP_MODEL}...")
      return process_image(image_path, client, force, model_to_use=BACKUP_MODEL)
    else:
      print(f"    [!] API Error: {e}")
      return "failed"
  except Exception as e:
    print(f"    [!] Unexpected error {image_path.name}: {e}")
    return "failed"


def main():
  parser = argparse.ArgumentParser(description="AI Tagging with Auto-Fallback")
  parser.add_argument("--path", required=True, help="Path to a JPG file or directory")
  parser.add_argument("--force", action="store_true", help="Rerun even if tags exist")
  args = parser.parse_args()

  script_dir = Path(__file__).parent
  key_file = script_dir / "LRTags.lrplugin" / "vision_key.txt"
  if not key_file.exists():
    print(f"Error: vision_key.txt not found.")
    return

  api_key = key_file.read_text(encoding="utf-8").strip()
  client = genai.Client(api_key=api_key)
  input_path = Path(args.path)

  files = []
  if input_path.is_file() and input_path.suffix.lower() in ['.jpg', '.jpeg']:
    files = [input_path]
  elif input_path.is_dir():
    files = list(input_path.glob("*.jpg")) + list(input_path.glob("*.jpeg"))

  if not files:
    print("No JPEG files found.")
    return

  print(f"Found {len(files)} JPEGs. Starting batch...")
  processed_count = 0

  for i, img_file in enumerate(files):
    result = process_image(img_file, client, args.force)

    if result == "success":
      processed_count += 1
      if i < len(files) - 1:
        time.sleep(13)  # Keep the 5 RPM safety delay
    elif result == "failed":
      print("Stopping: Both primary and backup limits might be exhausted.")
      break

  print(f"\nTask Complete. Processed {processed_count} new images.")


if __name__ == "__main__":
  main()
