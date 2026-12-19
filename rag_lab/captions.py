import base64
import hashlib
import json
import os
from pathlib import Path

import requests

from providers import CF_BASE


HERE = Path(__file__).resolve().parent
CACHE_FILE = HERE / "cache" / "captions.jsonl"


VISION_MODEL = "@cf/qwen/qwen3.8-27b"
CF_TOKEN = os.environ["CLOUDFLARE_API_TOKEN"]
CONTEXT_CHARS = 1500
CAPTION_MAX_TOKENS = 1024
TIMEOUT_SECONDS = 180
DECORATIVE = "DECORATIVE"

CAPTION_PROMPT = """You describe one figure from the student's lecture notes. Your description is
stored and later used to answer student's questions, therefore, it must be accurate and complete.
Rules:
1. If the image is only a logo, icon, decorative picture, or a stock photo with no actual study
content, reply EXACTLY as: DECORATIVE
2. Start with one line naming the kind of figure (flowchart, bar chart, line plot, diagram, infographic,
photo, table, but not limited to these) and its title if one is visible.
3. Transcribe every visible heading, label, legend entry and number exactly as written.
4. For a flowchart or process: list every step and every decision. For each arrow, follow from where the
line originates to its arrowhead and name the box it points to. The lines may be long, diagonal or
cross other lines. If you cannot tell where an arrow ends, mention "unclear" for that branch instead
of guessing.
5. For a chart or plot: name both axis with their units, and give the value of every bar or point
as read from the axis, marked as approximate.
6. For a table: reproduce exactly as a markdown table.
7. Describe only what is visible in the image. Do not add background knowledge, explanations or anything
that is not shown. If part of the image is unreadable, mention it.
8. Do not describe the colors, clothing, fonts, backgrounds or decorative styling unless they carry 
meaning, such as colors in a legend.
Reply with plain text and no preamble.
"""

_cache = None


def _load_cache():
    global _cache
    if _cache is None:
        _cache = {}
        if CACHE_FILE.exists():
            for line in CACHE_FILE.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                _cache[entry["key"]] = entry["caption"]
    return _cache


def _cache_key(png, context):
    digest = hashlib.sha256()
    for part in (VISION_MODEL, CAPTION_PROMPT, context):
        digest.update(part.encode("utf-8"))
    digest.update(png)
    return digest.hexdigest()


def _user_message(context):
    if not context:
        return "Describe the figure."
    return (
        "Text found elsewhere on the same page, for context only. Do not describe it:\n"
        f"{context}\n\nDescribe the figure."
    )
    

def _request_caption(png, context):
    image = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    response = requests.post(
        f"{CF_BASE}/{VISION_MODEL}",
        headers={"Authorization": f"Bearer {CF_TOKEN}"},
        json={
            "messages": [
                {"role": "system", "content": CAPTION_PROMPT},
                {"role": "user", "content": [
                    {"type":"text", "text": _user_message(context)},
                    {"type": "image_url", "image_url": {"url": image}},
                ]},
            ],
            "max_tokens": CAPTION_MAX_TOKENS,
        },
        timeout=TIMEOUT_SECONDS,
    )
    if not response.ok:
        raise RuntimeError(f"Cloudflare {response.status_code}: {response.text[:500]}")
    result = response.json().get("result") or {}
    if "response" in result:
        return str(result["response"]).strip()
    if "choices" in result:
        return str(result["choices"][0]["message"].get("content") or "").strip()
    raise RuntimeError(f"Unexpected caption reply: {response.text[:500]}")


def describe_figure(png, context=""):
    context = context[:CONTEXT_CHARS]
    cache = _load_cache()
    key = _cache_key(png, context)
    if key not in cache:
        caption = _request_caption(png, context)
        if not caption:
            raise RuntimeError("Empty caption returned; raise CAPTION_MAX_TOKENS or retry")
        cache[key] = caption
        CACHE_FILE.parent.mkdir(exist_ok=True)
        with CACHE_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "caption": caption}, ensure_ascii=False) + "\n")
    caption = cache[key]
    return None if caption == DECORATIVE else caption