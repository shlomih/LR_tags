import sys
import os
import json
import time
import argparse
import logging
from pathlib import Path
from google import genai
from google.genai import errors
from PIL import Image
from iptcinfo3 import IPTCInfo
from tqdm import tqdm

# Silence noisy metadata logs
logging.getLogger('iptcinfo').setLevel(logging.ERROR)

# --- Configuration ---
PRIMARY_MODEL = "gemini-2.5-flash"
BACKUP_MODEL = "gemini-2.5-flash-lite"
NUM_KEYWORDS = 45
RESIZE_MAX_PX = 1024

PROMPT = f"""Analyse this photo carefully and return a JSON object:
"keywords": a list of exactly {NUM_KEYWORDS} specific keywords for stock photography. 
"description": a single concise sentence describing the photo.
Do not return anything except the JSON."""


def get_available_models(client):
    """Fetch list of models supported by the API key."""
    try:
        return [m.name for m in client.models.list() if 'generateContent' in m.supported_actions]
    except Exception as e:
        print(f"Error checking models: {e}")
        return []


def write_metadata(image_path, keywords, description):
    """Writes keywords and caption to JPEG IPTC fields."""
    try:
        info = IPTCInfo(image_path, force=True)
        # Windows/Lightroom compatibility: encode strings to bytes
        info['keywords'] = [k.encode('utf-8') for k in keywords]
        info['caption/abstract'] = description.encode('utf-8')
        info.save()

        # Clean up the backup file created by iptcinfo3
        time.sleep(0.3)
        temp_file = str(image_path) + "~"
        if os.path.exists(temp_file):
            os.remove(temp_file)
        return True
    except Exception as e:
        print(f"\n[!] Metadata error on {image_path.name}: {e}")
        return False


def process_image(image_path, client, force_redo, model_to_use=None, is_fallback=False):
    """Handles resizing, AI call, and metadata writing for a single image."""
    if model_to_use is None:
        model_to_use = PRIMARY_MODEL

    # Skip if already tagged (unless force)
    if not force_redo:
        try:
            info = IPTCInfo(image_path, force=True)
            if len(info['keywords']) > 0:
                return "skipped"
        except:
            pass

    temp_thumb = image_path.parent / f"temp_{image_path.name}"

    try:
        # Resize for AI
        img = Image.open(image_path)
        img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
        img.save(temp_thumb, "JPEG")

        # AI Request
        response = client.models.generate_content(
            model=model_to_use,
            contents=[Image.open(temp_thumb), PROMPT]
        )

        # Parse JSON
        raw_text = response.text
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0]
        data = json.loads(raw_text.strip())

        # Save Tags
        if write_metadata(image_path, data['keywords'], data['description']):
            return "success"
        return "error"

    except errors.ClientError as e:
        if "429" in str(e) and not is_fallback:
            return process_image(image_path, client, force_redo, BACKUP_MODEL, True)
        return "error"
    except Exception:
        return "error"
    finally:
        if temp_thumb.exists():
            try:
                temp_thumb.unlink()
            except:
                pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True, help="Path to image or folder")
    parser.add_argument("--force", action="store_true", help="Redo photos that already have tags")
    args = parser.parse_args()

    # 1. API Key Setup
    script_dir = Path(__file__).parent
    key_file = script_dir / "vision_key.txt"
    if not key_file.exists():
        key_file = script_dir / "LRTags.lrplugin" / "vision_key.txt"

    if not key_file.exists():
        print("Error: vision_key.txt not found.")
        return

    client = genai.Client(api_key=key_file.read_text().strip())

    # 2. Pre-Check Models
    available = [m.split('/')[-1] for m in get_available_models(client)]
    global PRIMARY_MODEL
    if PRIMARY_MODEL not in available:
        if BACKUP_MODEL in available:
            print(f"Switching to backup: {BACKUP_MODEL}")
            PRIMARY_MODEL = BACKUP_MODEL
        else:
            print(f"Error: No access to {PRIMARY_MODEL}. Available: {available}")
            return

    # 3. Gather Files
    input_path = Path(args.path)
    files = list(input_path.glob("*.jpg")) + list(input_path.glob("*.jpeg")) if input_path.is_dir() else [input_path]

    if not files:
        print("No images found.")
        return

    print(f"--- Processing {len(files)} images ---")

    # 4. Progress Bar Loop
    with tqdm(total=len(files), desc="AI Tagging", unit="img") as pbar:
        for i, f in enumerate(files):
            pbar.set_postfix_str(f"File: {f.name[:15]}")
            status = process_image(f, client, args.force)
            pbar.update(1)

            # Delay to respect Free Tier 5 RPM limit
            if status == "success" and i < len(files) - 1:
                time.sleep(13)

    print("\nFinished!")


if __name__ == "__main__":
    main()
