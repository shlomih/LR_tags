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

# --- Configuration ---
# MODEL = "gemini-2.5-flash"
MODEL = "gemini-2.0-flash"  # Using stable flash model
NUM_KEYWORDS = 45
RESIZE_MAX_PX = 1024

LANGUAGE_MAP = {
  "en": "English",
  "he": "Hebrew",
  "es": "Spanish",
  "de": "German"
}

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


def get_full_prompt(num_keywords, language_name):
  return f"""Analyse this photo carefully for professional stock photography.
Return a valid JSON object with EXACTLY these keys:
1. "keywords": a list of exactly {num_keywords} highly relevant, specific keywords in {language_name}.
2. "description": a single concise 1-sentence description in {language_name}.
3. "is_editorial": boolean (true/false). Set to true if there are visible brand logos, trademarks, recognizable private property, or famous landmarks.
4. "technical_score": an integer from 1-10 (10 is perfect). Evaluate focus, noise, and sensor dust.
5. "quality_warning": a short string explaining any technical flaws if score < 8, else "".

CRITICAL: Return ONLY the JSON. All text must be in {language_name}."""


def write_metadata_to_jpeg(file_path, keywords, description, is_editorial, category_name):
  try:
    info = IPTCInfo(file_path, force=True)

    # 1. Keywords
    info['keywords'] = keywords

    # 2. Description (with Editorial prefix if needed)
    final_desc = f"[Editorial] {description}" if is_editorial else description
    info['caption/abstract'] = final_desc

    # 3. Subject Reference (For Adobe Stock categorization)
    if category_name in CATEGORY_EXTRAS:
      info['subject reference'] = CATEGORY_EXTRAS[category_name]['subject']

    info.save()

    # Cleanup temp backup file
    if os.path.exists(file_path + "~"):
      os.remove(file_path + "~")
    return True
  except Exception as e:
    print(f"    [!] Metadata Error: {e}")
    return False


def main():
  if len(sys.argv) < 3:
    print("Usage: python tagger.py <path> <out> <category> <lang>")
    sys.exit(1)

  image_path = sys.argv[1]
  output_path = sys.argv[2]
  category_name = sys.argv[3].lower() if len(sys.argv) > 3 else "none"
  lang_code = sys.argv[4].lower() if len(sys.argv) > 4 else "en"

  lang_name = LANGUAGE_MAP.get(lang_code, "English")
  prompt = get_full_prompt(NUM_KEYWORDS, lang_name)

  # Locate API Key
  script_dir = Path(__file__).parent
  key_file = script_dir / "vision_key.txt"
  if not key_file.exists():
    print(f"    [!] Error: vision_key.txt not found in {script_dir}")
    sys.exit(1)

  api_key = key_file.read_text(encoding="utf-8").strip()
  client = genai.Client(api_key=api_key)

  try:
    # 1. Resize for AI processing
    img = Image.open(image_path)
    img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
    temp_thumb = Path(image_path).parent / "temp_ai_eval.jpg"
    img.save(temp_thumb, "JPEG")

    # 2. AI Analysis
    print(f"    [→] Analyzing: {Path(image_path).name} (Lang: {lang_name})")
    response = client.models.generate_content(
      model=MODEL,
      contents=[Image.open(temp_thumb), prompt]
    )

    # Parse JSON
    text = response.text
    if "```json" in text:
      text = text.split("```json")[1].split("```")[0]
    result = json.loads(text.strip())

    # 3. Handle Technical Quality
    score = result.get("technical_score", 10)
    if score < 8:
      print(f"    [WARN] Technical Score: {score}/10. Reason: {result.get('quality_warning')}")

    # 4. Handle Editorial Status
    is_editorial = result.get("is_editorial", False)
    if is_editorial:
      print("    [INFO] Editorial status detected (Logos/Landmarks).")

    # 5. Apply Category Keywords
    if category_name in CATEGORY_EXTRAS:
      extra = CATEGORY_EXTRAS[category_name]['tags']
      # Put category tags first for search ranking
      final_keywords = extra + [k for k in result['keywords'] if k.capitalize() not in extra]
      result['keywords'] = final_keywords[:50]

    # 6. Save to File
    write_metadata_to_jpeg(image_path, result['keywords'], result['description'], is_editorial, category_name)

    # Save JSON for Lightroom update
    Path(output_path).write_text(json.dumps(result), encoding="utf-8")

    if temp_thumb.exists():
      temp_thumb.unlink()

    print(f"    [√] Success: {Path(image_path).name}")

  except Exception as e:
    print(f"    [!] Error processing image: {e}")


if __name__ == "__main__":
  main()
