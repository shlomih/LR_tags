"""The AI that looks at the photos.

A provider needs one method: ask(preview_path, prompt, schema) -> dict.
It raises FatalError when every photo would fail (a bad key, for example) and
RateLimited when waiting a little may help. To support another AI, add a class here.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "LRTags.lrplugin"))
import keystore  # noqa: E402
import tagger  # noqa: E402  the Lightroom plugin's Gemini code

# tagger.py turns on INFO logging when it is imported
logging.getLogger().setLevel(logging.WARNING)


class FatalError(RuntimeError):
    pass


class RateLimited(RuntimeError):
    pass


KEY_PAGE = "https://aistudio.google.com/apikey"


def gemini_key():
    """The key saved in the app or else, when run from the project folder, the plugin's."""
    key = keystore.load()
    if not key and not getattr(sys, "frozen", False):
        try:
            key = tagger.load_api_key()
        except (RuntimeError, OSError):
            pass
    return key


def check_key(key):
    """Ask Google about a key. Returns (True, False or None if Google did not say, reason)."""
    try:
        client = tagger.genai.Client(api_key=key, http_options={"api_version": "v1beta", "timeout": 15_000})
        client.models.get(model=tagger.MODELS[0])
        return True, ""
    except tagger.genai_errors.APIError as e:
        if e.code in (400, 401, 403):
            return False, "Google did not accept this key. Copy the whole key and try again."
        return (True, "") if e.code == 404 else (None, f"Google could not check the key now ({e.code}).")
    except Exception as e:
        return None, f"Google could not be reached ({type(e).__name__}). Check your internet connection."


class GeminiProvider:
    name = "Gemini"

    def __init__(self):
        key = gemini_key()
        if not key:
            raise FatalError("There is no Gemini key yet. Press \"Gemini key...\" to enter one.")
        self.client = tagger.make_client(key)

    def ask(self, preview_path, prompt, schema):
        config = {"response_mime_type": "application/json", "response_schema": schema}
        try:
            response = tagger.ask_gemini(self.client, preview_path, prompt, config)
        except tagger.FatalGeminiError as e:
            raise FatalError(
                "Google rejected your Gemini key. It may be wrong, deleted or restricted. "
                "Press \"Gemini key...\" to enter another one."
                if "API_KEY_INVALID" in str(e) else
                "Your Gemini key may not be used for this. In Google AI Studio, check that the Gemini "
                "API is allowed for the key's project and that the key has no restrictions.") from None
        except RuntimeError as e:
            if getattr(e.__cause__, "code", None) == 429:
                raise RateLimited(str(e)) from None
            raise
        return tagger.parse_result(response.text)
