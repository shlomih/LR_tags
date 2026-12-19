from google import genai
from pathlib import Path

# Locate the key in the plugin subfolder
script_dir = Path(__file__).parent
# key_file = script_dir / "LRTags.lrplugin" / "vision_key.txt"
key_file = script_dir / "vision_key.txt"

if not key_file.exists():
    print(f"Error: vision_key.txt not found at {key_file}")
else:
    api_key = key_file.read_text(encoding="utf-8").strip()

    # New SDK uses a Client object
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

    print("--- Models Available for Your API Key ---")
    try:
        for m in client.models.list():
            # In the new SDK, we check 'supported_actions'
            if 'generateContent' in (m.supported_actions or []):
                status = "[RECOMMENDED]" if "flash" in m.name.lower() else ""
                print(f"- {m.name} {status}")
    except Exception as e:
        print(f"Error connecting to Google: {e}")

    print("\nUse these names (e.g., 'gemini-1.5-flash') in your script's MODEL variable.")
