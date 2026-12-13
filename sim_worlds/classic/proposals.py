"""Proposal validation and the per-run request limit for the classic world."""

import json
import time
from http.client import HTTPException
from urllib.error import HTTPError

from ..openrouter import HALT_HTTP_CODES, REQUEST_INTERVAL, ProposalError, chat_completion
from .config import KINDS

MAX_CALLS = 45


def parse_options(content, count):
    if not isinstance(content, str):
        raise ProposalError("OpenRouter returned an empty response.")
    start, end = content.find("{"), content.rfind("}")
    try:
        items = json.loads(content[start:end + 1])["options"]
    except (KeyError, TypeError, ValueError) as error:
        raise ProposalError("The model did not return the expected options format.") from error
    if not isinstance(items, list):
        raise ProposalError("The model did not return the expected options format.")

    options, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            continue
        kind, say = item.get("kind"), item.get("say")
        if kind not in KINDS or kind in seen or not isinstance(say, str) or not say.strip():
            continue
        gain, risk = item.get("gain"), item.get("risk")
        if any(type(value) not in (int, float) or not 0 <= value <= 1 for value in (gain, risk)):
            continue
        seen.add(kind)
        options.append(dict(kind=kind, say=say.strip(), gain=gain, risk=risk))
        if len(options) == count:
            return options
    raise ProposalError(f"The model returned {len(options)} of {count} valid, distinct options.")


class OpenRouter:
    def __init__(self, api_key):
        self.api_key = api_key
        self.calls = 0
        self.last_call = None
        self.halted = None

    def can_meet(self):
        return self.halted is None and self.calls + 2 <= MAX_CALLS

    def propose(self, name, other, memories, count):
        if self.halted or self.calls >= MAX_CALLS:
            raise ProposalError(self.halted or "The request limit for this run was reached.")
        prompt = (
            f"You are {name} and just met {other} in a small town.\n"
            f"Your memories: {json.dumps(memories, ensure_ascii=False) if memories else 'None'}\n"
            f"Propose exactly {count} actions with distinct kinds. "
            "Choose from cooperate, trade, compete, and avoid. "
            'Return JSON only in this form: {"options":[{"kind":"cooperate",'
            '"say":"a short line in English","gain":0.5,"risk":0.5}]}. '
            "Both gain and risk must be numbers from 0 to 1."
        )
        if self.last_call is not None:
            time.sleep(max(0, REQUEST_INTERVAL - (time.monotonic() - self.last_call)))
        self.last_call = time.monotonic()
        self.calls += 1
        try:
            content = chat_completion(self.api_key, [{"role": "user", "content": prompt}],
                                      max_tokens=500, timeout=60)
        except HTTPError as error:
            error.close()
            message = f"OpenRouter returned HTTP {error.code}."
            if error.code in HALT_HTTP_CODES:
                self.halted = message
            raise ProposalError(message) from error
        except (OSError, HTTPException) as error:
            raise ProposalError("The OpenRouter connection failed or timed out.") from error
        except (ValueError, TypeError, KeyError, IndexError) as error:
            raise ProposalError("OpenRouter returned an unexpected response.") from error
        return parse_options(content, count)
