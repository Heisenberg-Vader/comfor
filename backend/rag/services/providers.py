import requests
from django.conf import settings
from groq import APIError, Groq, NotFoundError, RateLimitError


CLOUDFLARE_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
EMBED_BATCH_SIZE = 50
REQUEST_TIMEOUT_SECONDS = 60

_groq_client = None


class ProviderError(RuntimeError):
    """Raised when an external model provider fails or returns an unusable reply."""


def cloudflare_run(model, payload, timeout=REQUEST_TIMEOUT_SECONDS):
    """Run workers AI model and return content of the result field."""
    url = CLOUDFLARE_URL.format(account=settings.CLOUDFLARE_ACCOUNT_ID, model=model)
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}"},
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as e:
        raise ProviderError(f"Cloudflare Request Failed: {e}") from e
    
    if not response.ok:
        raise ProviderError(f"Cloudflare {response.status_code}: {response.text[:500]}")
    result = response.json().get("result")
    if result is None:
        raise ProviderError(f"Cloudflare reply without result: {response.text[:500]}")
    return result


def embed(texts):
    vectors = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start: start + EMBED_BATCH_SIZE]
        vectors.extend(cloudflare_run(settings.RAG_EMBED_MODEL, {"text": batch})["data"])
    return vectors


def _groq():
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(api_key=settings.GROQ_API_KEY)
    return _groq_client


def chat(messages, temperature=0, models=None):
    models = models or (settings.RAG_LLM_MODEL, settings.RAG_FALLBACK_LLM_MODEL)
    last_error = None
    
    for model in models:
        try:
            response = _groq().chat.completions.create(
                model=model, messages=messages, temperature=temperature
            )
        except (RateLimitError, NotFoundError) as e:
            last_error = e
            continue
        except APIError as e:
            raise ProviderError(f"Groq {model}: {e}") from e
        return response.choices[0].message.content or "", model
    raise RuntimeError(f"All groq models failed; last error: {last_error}")