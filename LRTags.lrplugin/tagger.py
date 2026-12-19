import sys, os, io, json, logging, time, tempfile, importlib
from pathlib import Path
from google import genai
from google.genai import errors as genai_errors
from PIL import Image

# Force UTF-8 on stdout/stderr so non-Latin paths (Hebrew folder names) log correctly
for _stream in ("stdout", "stderr"):
    try:
        getattr(sys, _stream).reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("iptcinfo").setLevel(logging.ERROR)
logger = logging.getLogger("lrtags")

# Tried in order; falls through on 404 (model gone), 429 (rate limit)
# or 5xx (model overloaded), or no answer in time. The "-latest" names track Google's newest release.
# The two fast Lite models come first; the bigger ones can take a minute or more.
MODELS = [
    "gemini-flash-lite-latest",
    "gemini-2.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-flash-latest",
]
# Without a limit the Gemini SDK waits forever when Google never answers
REQUEST_TIMEOUT_MS = 90_000
# Errors worth trying the next model for: API errors, timeouts, dropped connections
MODEL_ERRORS = [genai_errors.APIError]
for _name in ("httpx", "httpx2"):  # google-genai uses one or the other, depending on its version
    try:
        MODEL_ERRORS.append(importlib.import_module(_name).TransportError)
    except ImportError:
        pass
MODEL_ERRORS = tuple(MODEL_ERRORS)
# Spell out the answer format: the Lite models sometimes return a list otherwise
JSON_CONFIG = {
    "response_mime_type": "application/json",
    "response_schema": {
        "type": "OBJECT",
        "properties": {
            "keywords": {"type": "ARRAY", "items": {"type": "STRING"}},
            "description": {"type": "STRING"},
            "is_editorial": {"type": "BOOLEAN"},
        },
        "required": ["keywords", "description"],
    },
}
RESIZE_MAX_PX = 1024
NUM_KEYWORDS = 45


class FatalGeminiError(RuntimeError):
    """A key or permission problem: every photo would fail the same way."""


def load_api_key():
    key_file = Path(__file__).parent / "vision_key.txt"
    if not key_file.exists():
        raise RuntimeError(f"vision_key.txt not found at {key_file}")

    api_key = key_file.read_text(encoding="utf-8-sig").strip().strip('"').strip("'")

    if not api_key:
        raise RuntimeError("vision_key.txt is empty.")

    # Two valid formats:
    #   "AIza..."  legacy standard key  (rejected by Google from Sept 2026)
    #   "AQ.Ab..." auth key             (current default from AI Studio)
    if not (api_key.startswith("AIza") or api_key.startswith("AQ.")):
        raise RuntimeError(
            "vision_key.txt does not look like a Google AI API key "
            "(expected 'AIza...' or 'AQ....'). "
            "Get a new one at https://aistudio.google.com/apikey"
        )
    if api_key.startswith("AIza"):
        logger.info(
            "Note: this is a legacy Standard key. Google rejects unrestricted "
            "Standard keys and drops all Standard keys in September 2026. "
            "Create an auth key at https://aistudio.google.com/apikey"
        )
    return api_key


def make_client(api_key):
    return genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": REQUEST_TIMEOUT_MS})


def make_thumb(image_path, dest):
    with Image.open(image_path) as img:
        img = img.convert("RGB")
        img.thumbnail((RESIZE_MAX_PX, RESIZE_MAX_PX))
        img.save(dest, "JPEG", quality=85)


def call_gemini(client, thumb_path, lang_code):
    prompt = (
        f"Analyse this photo for stock photography. Return ONLY a JSON object with:\n"
        f'"keywords": a list of exactly {NUM_KEYWORDS} specific single-concept keywords.\n'
        f'"description": one concise sentence describing the photo.\n'
        f'"is_editorial": boolean, true if it shows identifiable people, logos, '
        f"trademarks or a news/event context.\n"
        f"Write keywords and description in this language: {lang_code}"
    )

    return ask_gemini(client, thumb_path, prompt, JSON_CONFIG)


def ask_gemini(client, thumb_path, prompt, config):
    """Ask each model in turn and return the first answer."""
    with Image.open(thumb_path) as thumb:
        last_err = None
        for model in MODELS:
            try:
                logger.info(f"Sending to Gemini ({model})...")
                return client.models.generate_content(
                    model=model,
                    contents=[thumb, prompt],
                    config=config,
                )
            except MODEL_ERRORS as e:
                msg = str(e)
                # An invalid key will never succeed on another model - stop now.
                if "API_KEY_INVALID" in msg or "API key not valid" in msg:
                    raise FatalGeminiError(
                        "Google rejected the API key (API_KEY_INVALID).\n"
                        "The key in LRTags.lrplugin\\vision_key.txt is expired, deleted "
                        "or restricted.\n"
                        "Fix: create a new key at https://aistudio.google.com/apikey and "
                        "paste it into vision_key.txt (key only, no quotes, no spaces)."
                    ) from None
                if "PERMISSION_DENIED" in msg or "SERVICE_DISABLED" in msg:
                    raise FatalGeminiError(
                        "The key is valid but the Generative Language API is not enabled "
                        "for its project, or the key has API/IP restrictions."
                    ) from None
                last_err = e
                logger.info(f"  {model} failed ({msg[:120]}), trying next model...")
        raise RuntimeError(f"All models failed. Last error: {last_err}") from last_err


def parse_result(raw_text):
    text = (raw_text or "").strip()
    if "```" in text:
        # strip ```json ... ``` fences
        parts = text.split("```")
        for p in parts:
            p = p.strip()
            if p.startswith("json"):
                p = p[4:].strip()
            if p.startswith(("{", "[")):
                text = p
                break
    result = json.loads(text)
    if isinstance(result, list) and len(result) == 1:
        result = result[0]  # [{...}] instead of {...}
    if not isinstance(result, dict):
        raise RuntimeError(f"Unexpected answer from the model: {text[:300]}")
    return result


def write_metadata_to_jpeg(file_path, keywords, description, is_editorial):
    try:
        from iptcinfo3 import IPTCInfo  # only here: the Stock Tagger app does without it
        info = IPTCInfo(file_path, force=True)
        info["keywords"] = [str(k).encode("utf-8") for k in keywords]
        final_desc = f"[Editorial] {description}" if is_editorial else description
        info["caption/abstract"] = str(final_desc).encode("utf-8")
        info.save()

        # iptcinfo3 leaves a "~" backup next to the file on Windows
        time.sleep(0.2)
        backup = str(file_path) + "~"
        if os.path.exists(backup):
            os.remove(backup)
        return True
    except Exception as e:
        logger.error(f"Metadata Write Failed: {e}")
        return False


def main():
    if len(sys.argv) < 5:
        logger.error(f"Missing arguments. Received: {sys.argv}")
        sys.exit(1)

    image_path, output_path, category, lang_code = sys.argv[1:5]

    # Never leave scratch files inside the Lightroom export folder
    fd, temp_thumb = tempfile.mkstemp(prefix="lrtags_", suffix=".jpg")
    os.close(fd)
    temp_thumb = Path(temp_thumb)

    # Clear any stale result from a previous photo
    try:
        Path(output_path).unlink(missing_ok=True)
    except Exception:
        pass

    exit_code = 0
    try:
        client = make_client(load_api_key())

        logger.info(f"Creating temp thumb for {image_path}...")
        make_thumb(image_path, temp_thumb)

        response = call_gemini(client, temp_thumb, lang_code)
        result = parse_result(response.text)

        if not result.get("keywords"):
            raise RuntimeError(f"Model returned no keywords. Raw: {response.text[:300]}")

        if write_metadata_to_jpeg(
            image_path,
            result["keywords"],
            result.get("description", ""),
            result.get("is_editorial", False),
        ):
            Path(output_path).write_text(json.dumps(result), encoding="utf-8")
            logger.info(f"Success! {len(result['keywords'])} tags applied.")
        else:
            exit_code = 1

    except RuntimeError as e:
        # Expected / actionable failures: short message, no scary traceback
        logger.error(f"ERROR: {e}")
        exit_code = 1
    except Exception as e:
        logger.error(f"CRITICAL ERROR: {e}")
        import traceback
        logger.error(traceback.format_exc())
        exit_code = 1
    finally:
        try:
            temp_thumb.unlink(missing_ok=True)
        except Exception as e:
            logger.error(f"Temp cleanup failed: {e}")

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
