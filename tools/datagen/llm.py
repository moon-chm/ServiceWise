"""Minimal client for LM Studio's local OpenAI-compatible server (localhost only)."""

import json
import time
import urllib.request

URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL = "qwen35-datagen"  # qwen/qwen3.5-9b Q4_K_M loaded under this identifier
MODEL_DESCRIPTION = "qwen/qwen3.5-9b (GGUF Q4_K_M, lmstudio-community) via LM Studio, reasoning_effort=none"


def chat(prompt: str, seed: int, max_tokens: int = 700, temperature: float = 0.9, top_p: float = 0.95,
         retries: int = 2) -> dict:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "seed": seed,
        "stream": False,
        "reasoning_effort": "none",  # verified in Phase 2: the only reliable way to disable thinking
    }
    last_error = None
    for attempt in range(retries + 1):
        start = time.perf_counter()
        try:
            req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as resp:
                out = json.loads(resp.read())
            return {
                "content": (out["choices"][0]["message"].get("content") or "").strip(),
                "finish_reason": out["choices"][0].get("finish_reason"),
                "completion_tokens": out.get("usage", {}).get("completion_tokens"),
                "seconds": round(time.perf_counter() - start, 3),
                "attempt": attempt,
            }
        except Exception as exc:  # network hiccup or server busy; retried, then reported
            last_error = repr(exc)
            time.sleep(2)
    return {"content": "", "error": last_error, "attempt": retries}


def json_lines(text: str) -> list:
    """Parse one JSON object per line, ignoring code fences and junk lines."""
    rows = []
    for line in text.splitlines():
        line = line.strip().rstrip(",")
        if not line.startswith("{"):
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows
