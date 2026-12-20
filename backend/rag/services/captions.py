import base64
import hashlib

from django.conf import settings

from rag.models import FigureCaption
from rag.services.providers import ProviderError, cloudflare_run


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


def _cache_key(png, context):
    digest = hashlib.sha256()
    for part in (settings.RAG_VISION_MODEL, CAPTION_PROMPT, context):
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
    response = cloudflare_run(
        settings.RAG_VISION_MODEL,
        {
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
    if "response" in response:
        text = str(response["response"])
    elif "choices" in response:
        text = response["choices"][0]["message"].get("content") or ""
    else:
        raise ProviderError(f"Unexpected caption reply with keys {list(response)}")
    text = text.strip()
    if not text:
        raise ProviderError("Empty caption returned; the output token limit may be too low.")
    return text


def describe_figure(png, context=""):
    context = context[:CONTEXT_CHARS]
    key = _cache_key(png, context)
    caption = FigureCaption.objects.filter(key=key).values_list("caption", flat=True).first()
    if caption is None:
        caption = _request_caption(png, context)
        FigureCaption.objects.get_or_create(
            key=key,
            defaults={"caption": caption, "model": settings.RAG_VISION_MODEL}
        )
    return None if caption == DECORATIVE else caption