"""Minimal Gemini client: extraction only, JSON out, every item with a quote."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta"
URL = API + "/models/{model}:generateContent"


def _version_key(name: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", name.split("-")[1])) if "-" in name else ()


def pick_model() -> str:
    """Use GEMINI_MODEL if set; otherwise ask the API for the newest stable
    'flash' model that supports generateContent. Model names change often."""
    if os.environ.get("GEMINI_MODEL"):
        return os.environ["GEMINI_MODEL"]
    req = urllib.request.Request(API + "/models?pageSize=200",
                                 headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        models = json.loads(r.read()).get("models", [])
    names = [m["name"].removeprefix("models/") for m in models
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    stable = [n for n in names if re.fullmatch(r"gemini-[\d.]+-flash", n)]
    if not stable:
        raise RuntimeError(f"no stable flash model found among: {', '.join(names[:20])}")
    return max(stable, key=_version_key)


MODEL = "unselected"


def generate_json(prompt: str, schema: dict, tries: int = 3) -> dict:
    global MODEL
    if MODEL == "unselected":
        MODEL = pick_model()
        print(f"using Gemini model {MODEL}")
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
