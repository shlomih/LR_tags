import google.generativeai as genai
from pathlib import Path

script_dir = Path(__file__).parent
key_file = script_dir / "vision_key.txt"
api_key = key_file.read_text(encoding="utf-8").strip()

genai.configure(api_key=api_key)

print("Models you can use for tagging:")
for m in genai.list_models():
    if 'generateContent' in m.supported_generation_methods:
        print(f"- {m.name}")
