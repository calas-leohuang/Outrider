#!/usr/bin/env python3
"""DeepSeek chat client shared by the search and baseline drivers.

Set DEEPSEEK_API_KEY in the environment. Requests use the Python standard
library so that the client works in both predictor environments.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

API_BASE = os.environ.get("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")
# Pin the real model name (2026-08 API has only v4-flash/v4-pro; aliases get re-pointed server-side, no longer relied on).
DEFAULT_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")

# Old aliases/spellings → current real name (all resolve to v4-flash, matching the model actually served in historical runs)
_ALIAS = {"deepseek-r1": "deepseek-v4-flash", "deepseek-reasoner": "deepseek-v4-flash",
          "deepseek-v3": "deepseek-v4-flash", "deepseek-chat": "deepseek-v4-flash"}

# Cumulative usage for post-run cost accounting (controlled experiments report token consumption of both arms)
USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


class DeepSeekError(RuntimeError):
    pass


def api_key() -> str:
    k = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not k:
        raise DeepSeekError("Set DEEPSEEK_API_KEY before requesting a model reply.")
    return k


def chat(messages: list[dict],
         model: str | None = None,
         temperature: float = 1.0,
         max_tokens: int = 8192,
         timeout: int = 1800,
         retries: int = 4) -> str:
    """One chat/completions call; returns the reply text.

    Retries with exponential backoff on failure (429/5xx/network errors); 4xx parameter
    errors raise immediately — those are our own mistakes, retrying only wastes quota.
    """
    model = _ALIAS.get(model or DEFAULT_MODEL, model or DEFAULT_MODEL)
    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }).encode("utf-8")

    last = None
    for attempt in range(retries):
        req = urllib.request.Request(
            API_BASE.rstrip("/") + "/chat/completions",
            data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + api_key()},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            u = data.get("usage") or {}
            USAGE["calls"] += 1
            USAGE["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
            USAGE["completion_tokens"] += int(u.get("completion_tokens") or 0)
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            last = "HTTP %s: %s" % (e.code, detail)
            if e.code in (400, 401, 403, 404, 422):     # our own problem; retrying is pointless
                raise DeepSeekError(last) from None
        except Exception as e:                           # network / timeout / parse
            last = "%s: %s" % (type(e).__name__, str(e)[:200])
        if attempt < retries - 1:
            wait = 5 * (2 ** attempt)
            sys.stderr.write("[deepseek] attempt %d failed (%s), retrying in %ds\n" % (attempt + 1, last, wait))
            time.sleep(wait)
    raise DeepSeekError("still failing after %d retries. Last error: %s" % (retries, last))


def usage_summary() -> str:
    return ("%d calls | prompt %d tok | completion %d tok | total %d tok"
            % (USAGE["calls"], USAGE["prompt_tokens"], USAGE["completion_tokens"],
               USAGE["prompt_tokens"] + USAGE["completion_tokens"]))


def _selftest() -> int:
    """Smoke test: verify the key works, the model name is valid, and a reply comes back."""
    try:
        api_key()
    except DeepSeekError as e:
        print("✗", e)
        return 1
    print("endpoint: %s" % API_BASE)
    print("model   : %s  (CoGNN config says deepseek-r1 → mapped to this)" % DEFAULT_MODEL)
    print("sending a minimal request ...")
    t0 = time.time()
    try:
        out = chat([{"role": "user",
                     "content": "Reply with exactly the two characters: OK"}],
                   max_tokens=64, timeout=180)
    except DeepSeekError as e:
        print("call failed:", e)
        return 1
    print("reply   : %r   (%.1fs)" % (out.strip()[:80], time.time() - t0))
    print("usage   : %s" % usage_summary())
    print("DeepSeek channel OK")
    return 0


if __name__ == "__main__":
    sys.exit(_selftest())
