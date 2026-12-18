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

MODEL = "unselected"        # the model that produced the last successful answer
_CANDIDATES: list[str] = []
_SEARCH_OFF = ""            # set once search quota runs out, so later requests skip straight to guessing


def _version_key(name: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", name.split("-")[1])) if "-" in name else ()


def pick_models() -> list[str]:
    """Models to try, in order. GEMINI_MODEL (comma-separated) wins if set.
    Otherwise ask the API: newest stable flash, then flash-lite, then older
    flash models. Model names change often, so nothing is hard-coded."""
    if os.environ.get("GEMINI_MODEL"):
        return [m.strip() for m in os.environ["GEMINI_MODEL"].split(",") if m.strip()]
    req = urllib.request.Request(API + "/models?pageSize=200",
                                 headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        models = json.loads(r.read()).get("models", [])
    names = [m["name"].removeprefix("models/") for m in models
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    flash = sorted((n for n in names if re.fullmatch(r"gemini-[\d.]+-flash", n)), key=_version_key, reverse=True)
    lite = sorted((n for n in names if re.fullmatch(r"gemini-[\d.]+-flash-lite", n)), key=_version_key, reverse=True)
    order = flash[:1] + lite[:1] + flash[1:3]
    if not order:
        raise RuntimeError(f"no stable flash model found among: {', '.join(names[:20])}")
    return order


def _call(model: str, body: bytes) -> dict:
    req = urllib.request.Request(URL.format(model=model), data=body, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read())
    return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])


def generate_json(prompt: str, schema: dict, tries_per_model: int = 2) -> dict:
    global MODEL, _CANDIDATES
    if not _CANDIDATES:
        _CANDIDATES = pick_models()
        print(f"Gemini models, in order of preference: {', '.join(_CANDIDATES)}")
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema},
    }).encode()
    errors = []
    for model in _CANDIDATES:
        for i in range(tries_per_model):
            try:
                result = _call(model, body)
                MODEL = model
                return result
            except urllib.error.HTTPError as e:
                errors.append(f"{model}: HTTP {e.code}")
                if e.code not in (429, 500, 503):
                    break                       # not retryable on this model
            except Exception as e:  # noqa: BLE001
                errors.append(f"{model}: {e!r}"[:200])
            time.sleep(15 * (i + 1))           # free tier: back off before retrying
    raise RuntimeError("Gemini call failed: " + "; ".join(errors))


def quota_exhausted(err: Exception) -> bool:
    """True when every model answered 429: the free tier's daily quota is used up."""
    parts = str(err).removeprefix("Gemini call failed: ").split("; ")
    return bool(parts) and all("HTTP 429" in p for p in parts)


def search_text(prompt: str, tries_per_model: int = 2) -> str:
    """Ask with Google Search turned on. Returns the answer's text followed by
    the titles of the pages it drew on (usually their domains), for the caller
    to check; nothing here is trusted as a fact."""
    global _CANDIDATES, _SEARCH_OFF
    if _SEARCH_OFF:
        raise RuntimeError(f"Gemini search skipped: {_SEARCH_OFF}")
    if not _CANDIDATES:
        _CANDIDATES = pick_models()
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0},
    }).encode()
    errors = []
    for model in _CANDIDATES:
        for i in range(tries_per_model):
            req = urllib.request.Request(URL.format(model=model), data=body, method="POST", headers={
                "Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    cand = json.loads(r.read())["candidates"][0]
                text = " ".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
                chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
                return "\n".join([text, *(c.get("web", {}).get("title", "") for c in chunks)])
            except urllib.error.HTTPError as e:
                errors.append(f"{model}: HTTP {e.code}")
                if e.code not in (500, 503):
                    break                       # 429 included: search has its own quota, a retry won't help
            except Exception as e:  # noqa: BLE001
                errors.append(f"{model}: {e!r}"[:200])
            time.sleep(10 * (i + 1))
    if errors and all("HTTP 429" in e for e in errors):
        # Search quota used up (or never granted on a free key): don't wait on it again this run.
        _SEARCH_OFF = "quota exceeded on every model"
    raise RuntimeError("Gemini search failed: " + "; ".join(errors))
