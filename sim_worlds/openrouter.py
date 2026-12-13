"""OpenRouter transport shared by both simulations."""

import json
import urllib.request


MODEL = "nvidia/nemotron-3.5-super-vl:free"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
REQUEST_INTERVAL = 4
HALT_HTTP_CODES = frozenset({401, 402, 403, 404, 429})


class ProposalError(Exception):
    """An unavailable or invalid model proposal."""


def chat_completion(api_key, messages, *, max_tokens, timeout, temperature=None):
    body = {
        "model": MODEL,
        "messages": messages,
        "reasoning": {"enabled": False},
        "max_tokens": max_tokens,
    }
    if temperature is not None:
        body["temperature"] = temperature
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)["choices"][0]["message"]["content"]
