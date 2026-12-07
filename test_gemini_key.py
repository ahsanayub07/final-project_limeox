"""Step 1 of summarization: check the Gemini API key and list usable models.
Reads GEMINI_API_KEY from .env. Never prints the key."""
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("GEMINI_API_KEY")
if not key:
    sys.exit("STOP: GEMINI_API_KEY is missing in .env")

base = "https://generativelanguage.googleapis.com/v1beta"
headers = {"x-goog-api-key": key}

r = requests.get(f"{base}/models", headers=headers, params={"pageSize": 200}, timeout=30)
print("List models HTTP status:", r.status_code)
if r.status_code != 200:
    print(r.text[:500])
    sys.exit(1)

print("\nModels that can generate text:")
names = []
for m in r.json().get("models", []):
    if "generateContent" in m.get("supportedGenerationMethods", []):
        names.append(m["name"].replace("models/", ""))
for n in sorted(names):
    print("  ", n)

model = sys.argv[1] if len(sys.argv) > 1 else None
if model:
    body = {"contents": [{"parts": [{"text": "Summarize in one simple sentence: The city council voted on Monday to build a new bridge over the river, which should reduce traffic."}]}]}
    r = requests.post(f"{base}/models/{model}:generateContent", headers=headers, json=body, timeout=60)
    print(f"\nTest call to {model}: HTTP {r.status_code}")
    if r.status_code == 200:
        try:
            print("Reply:", r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception:
            print(r.text[:500])
    else:
        print(r.text[:500])
else:
    print("\nNext: run again with one model name from the list, for example:")
    print("  python test_gemini_key.py MODEL_NAME")
    