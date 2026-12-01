"""Minimal Gemini client: extraction only, JSON out, every item with a quote."""

from __future__ import annotations

import json
import os
import time
import urllib.request

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def generate_json(prompt: str, schema: dict, tries: int = 3) -> dict:
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema},
    }).encode()
    last = None
    for i in range(tries):
        req = urllib.request.Request(URL.format(model=MODEL), data=body, method="POST", headers={
            "Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.loads(r.read())
            return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300]!r}"
            if e.code not in (429, 500, 503):
                break
        except Exception as e:  # noqa: BLE001
            last = repr(e)
        time.sleep(20 * (i + 1))   # free tier: back off on rate limits
    raise RuntimeError(f"Gemini call failed: {last}")
