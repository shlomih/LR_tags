"""The AI that looks at the photos.

A provider needs one method: ask(preview_path, prompt, schema) -> dict.
It raises FatalError when every photo would fail (a bad key, for example) and
RateLimited when waiting a little may help. To support another AI, add a class here.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "LRTags.lrplugin"))
import tagger  # noqa: E402  the Lightroom plugin's Gemini code

# tagger.py turns on INFO logging when it is imported
logging.getLogger().setLevel(logging.WARNING)


class FatalError(RuntimeError):
    pass


class RateLimited(RuntimeError):
    pass


class GeminiProvider:
    name = "Gemini"

    def __init__(self):
        try:
            self.client = tagger.make_client(tagger.load_api_key())
        except RuntimeError as e:
            raise FatalError(str(e)) from None

    def ask(self, preview_path, prompt, schema):
        config = {"response_mime_type": "application/json", "response_schema": schema}
        try:
            response = tagger.ask_gemini(self.client, preview_path, prompt, config)
        except tagger.FatalGeminiError as e:
            raise FatalError(str(e)) from None
        except RuntimeError as e:
            if getattr(e.__cause__, "code", None) == 429:
                raise RateLimited(str(e)) from None
            raise
        return tagger.parse_result(response.text)
