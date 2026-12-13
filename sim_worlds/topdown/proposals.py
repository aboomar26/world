"""Proposals, goal planning, and the persistent daily request limit."""

import datetime
import json
import sqlite3
import threading
import time
from contextlib import closing
from http.client import HTTPException
from urllib.error import HTTPError

from ..openrouter import HALT_HTTP_CODES, REQUEST_INTERVAL, ProposalError, chat_completion
from .config import KINDS, RES

DAILY_LIMIT = 45


def utc_day():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


class OpenRouter:
    def __init__(self, api_key, usage_path):
        self.api_key, self.usage_path = api_key, usage_path
        self.lock = threading.Lock()
        self.halted = None
        day = utc_day()
        with closing(sqlite3.connect(usage_path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, calls INTEGER, last REAL)")
            row = db.execute("SELECT calls FROM usage WHERE day = ?", (day,)).fetchone()
        self.usage = day, row[0] if row else 0

    def calls_today(self):
        day, calls = self.usage
        return calls if day == utc_day() else 0

    def record_attempt(self):
        try:
            while True:
                with closing(sqlite3.connect(self.usage_path)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    day, now = utc_day(), time.time()
                    row = db.execute("SELECT day, calls, last FROM usage ORDER BY day DESC LIMIT 1").fetchone()
                    calls = row[1] if row and row[0] == day else 0
                    self.usage = day, calls
                    if calls >= DAILY_LIMIT:
                        raise ProposalError("The daily request limit was reached.")
                    delay = min(REQUEST_INTERVAL, row[2] + REQUEST_INTERVAL - now) if row else 0
                    if delay <= 0:
                        db.execute("INSERT OR REPLACE INTO usage VALUES (?, ?, ?)", (day, calls + 1, now))
                if delay <= 0:
                    self.usage = day, calls + 1
                    return
                time.sleep(delay)
        except sqlite3.Error as error:
            self.halted = "Could not save the OpenRouter usage counter."
            raise ProposalError(self.halted) from error

    def request_json(self, system, user, temperature):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        with self.lock:
            if self.halted:
                raise ProposalError(self.halted)
            self.record_attempt()
            try:
                content = chat_completion(self.api_key, messages, max_tokens=550, timeout=90,
                                          temperature=temperature)
                if not isinstance(content, str):
                    raise ValueError("Missing content")
                data = json.loads(content[content.index("{"):content.rindex("}") + 1])
            except HTTPError as error:
                error.close()
                message = f"OpenRouter: HTTP {error.code}"
                if error.code in HALT_HTTP_CODES:
                    self.halted = message
                raise ProposalError(message) from error
            except (OSError, HTTPException) as error:
                raise ProposalError("Could not connect to OpenRouter.") from error
            except (KeyError, IndexError, TypeError, ValueError) as error:
                raise ProposalError("The model did not return valid JSON.") from error
        return data


def option_request(me, other, res):
    cortisol = me.h["cortisol"]
    count = 4 if cortisol < 0.4 else 3 if cortisol < 0.7 else 2
    memories = me.recall(other)
    temperature = round(0.3 + 0.9 * me.h["noradrenaline"], 2)
    user = (f"You and {other} arrived at the same {RES[res]} site.\n"
            f"Your memories: {json.dumps(memories, ensure_ascii=False) if memories else 'None'}\n"
            f"Propose exactly {count} distinct actions from share, negotiate, grab, and leave. "
            'Return JSON only: {"options":[{"kind":"share","say":"a short line in English",'
            '"gain":0.5,"risk":0.5,"goal":0.5}]}\n'
            "Rate gain, risk, and how well each action serves your goal from 0 to 1.")
    return (me.prompt, user, temperature), count, memories


def valid_rating(value):
    return type(value) in (int, float) and 0 <= value <= 1


def ask_options(router, request, count):
    data = router.request_json(*request)
    items = data.get("options") if isinstance(data, dict) else None
    options, seen = [], set()
    for item in items if isinstance(items, list) else ():
        if not isinstance(item, dict):
            continue
        kind, say = item.get("kind"), item.get("say")
        if not isinstance(kind, str) or kind not in KINDS or kind in seen:
            continue
        if not isinstance(say, str) or not say.strip():
            continue
        ratings = {key: item.get(key) for key in ("gain", "risk", "goal")}
        if all(map(valid_rating, ratings.values())):
            options.append(dict(kind=kind, say=say.strip(), **ratings))
            seen.add(kind)
            if len(options) == count:
                return options
    raise ProposalError("The model returned fewer valid, distinct options than requested.")
