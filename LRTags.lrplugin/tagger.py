import sys, os, json, logging, time
from pathlib import Path
from google import genai
from PIL import Image
from iptcinfo3 import IPTCInfo

# Setup minimal logging to console (which Lua captures to the file)
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger('lrtags')

MODEL = "gemini-2.5-flash"
RESIZE_MAX_PX = 1024


def write_metadata_to_jpeg(file_path, keywords, description, is_editorial):
    try:
        info = IPTCInfo(file_path, force=True)
        info['keywords'] = [k.encode('utf-8') for k in keywords]
        final_desc = f"[Editorial] {description}" if is_editorial else description
        info['caption/abstract'] = final_desc.encode('utf-8')
        info.save()

        # Windows-specific cleanup
        time.sleep(0.2)
        temp = str(file_path) + "~"
        if os.path.exists(temp): os.remove(temp)
        return True
    except Exception as e:
        logger.error(f"Metadata Write Failed: {e}")
        return False


def main():
    # Capture all args
    if len(sys.argv) < 5:
        logger.error(f"Missing arguments. Received: {sys.argv}")
        sys.exit(1)

    image_path, output_path, category, lang_code = sys.argv[1:5]
    temp_thumb = Path(image_path).parent / f"temp_{Path(image_path).name}"

    try:
        # 1. Load API Key
        key_file = Path(__file__).parent / "vision_key.txt"
        if not key_file.exists():
            raise FileNotFoundError(f"vision_key.txt not found at {key_file}")

        api_key = key_file.read_text().strip()
        client = genai.Client(api_key=api_key)

        # 2. Resize for AI
        logger.info(f"Creating temp thumb for {image_path}...")
        img = Image.open(image_path)
        img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
        img.save(temp_thumb, "JPEG")

        # 3. Call AI
        prompt = f"Analyse this photo. Return JSON: 'keywords' (45), 'description', 'is_editorial' (bool). Language: {lang_code}"
        logger.info("Sending to Gemini AI...")

        response = client.models.generate_content(
            model=MODEL,
            contents=[Image.open(temp_thumb), prompt]
        )

        # 4. Parse Results
        raw_text = response.text
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0]

        result = json.loads(raw_text.strip())

        # 5. Apply to Photo
        if write_metadata_to_jpeg(image_path, result['keywords'], result['description'],
                                  result.get('is_editorial', False)):
            # Create the success flag file for Lightroom
            Path(output_path).write_text(json.dumps(result), encoding="utf-8")
            logger.info("Success! Tags applied.")

    except Exception as e:
        logger.error(f"CRITICAL ERROR: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())

    finally:
        # ALWAYS delete the temp file, even if we crashed
        if temp_thumb.exists():
            try:
                temp_thumb.unlink()
                logger.info("Temp file cleaned up.")
            except Exception as e:
                logger.error(f"CRITICAL ERROR: finally {str(e)}")
                pass


if __name__ == "__main__":
    main()
