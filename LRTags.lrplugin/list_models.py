import google.generativeai as genai
from pathlib import Path

# Locate the key in the plugin subfolder as per our new structure
script_dir = Path(__file__).parent
key_file = script_dir / "LRTags.lrplugin" / "vision_key.txt"

if not key_file.exists():
    print(f"Error: vision_key.txt not found at {key_file}")
else:
    api_key = key_file.read_text(encoding="utf-8").strip()
    genai.configure(api_key=api_key)

    print("--- Models Available for Your API Key ---")
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            # Highlight Flash models as they are preferred for this project
            status = "[RECOMMENDED]" if "flash" in m.name.lower() else ""
            print(f"- {m.name} {status}")
    print("\nCopy the name (e.g., 'models/gemini-2.5-flash') into your script's MODEL variable.")
