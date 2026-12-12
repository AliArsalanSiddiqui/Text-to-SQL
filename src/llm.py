"""LLM clients (Gemini, Groq, Ollama) with throttling, retry/backoff and a response cache.

The cache makes evaluation runs resumable and reproducible: the same
(provider, model, temperature, run_id, prompt) is only ever sent once. A cached
response keeps its ORIGINAL latency and token counts so that latency statistics
stay valid after a resume.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass

import requests

from . import config

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "ollama": "qwen2.5-coder:7b",
}  # Free-tier model names change often -> override with LLM_MODEL in .env


@dataclass
class LLMResponse:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    cached: bool = False
    model: str = ""


class ResponseCache:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS cache (k TEXT PRIMARY KEY, v TEXT)")
        self._db.commit()

    def get(self, key: str):
        with self._lock:
            row = self._db.execute("SELECT v FROM cache WHERE k=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, value: dict):
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO cache VALUES (?,?)", (key, json.dumps(value)))
            self._db.commit()


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, provider: str | None = None, model: str | None = None,
                 temperature: float | None = None, rpm: float | None = None,
                 cache_path: str | None = None, timeout_s: int = 90, max_output_tokens: int = 700):
        self.provider = (provider or config.LLM_PROVIDER).lower()
        if self.provider not in DEFAULT_MODELS:
            raise ValueError(f"Unknown provider {self.provider!r} (use gemini | groq | ollama)")
        self.model = model or config.LLM_MODEL or DEFAULT_MODELS[self.provider]
        self.temperature = config.LLM_TEMPERATURE if temperature is None else temperature
        self.min_interval = 60.0 / float(rpm or config.LLM_RPM)
        self.timeout_s = timeout_s
        self.max_output_tokens = max_output_tokens
        self.cache = ResponseCache(cache_path) if cache_path else None
        self._last_call = 0.0
        self._lock = threading.Lock()

    # ---------- public ----------
    def generate(self, system: str, user: str, run_id: int = 0) -> LLMResponse:
        key = hashlib.sha256(json.dumps(
            [self.provider, self.model, self.temperature, run_id, system, user]).encode()).hexdigest()
        if self.cache:
            hit = self.cache.get(key)
            if hit:
                return LLMResponse(**{**hit, "cached": True})
        self._throttle()
        t0 = time.perf_counter()
        text, p, c = self._call_with_backoff(system, user)
        resp = LLMResponse(text=text, prompt_tokens=p, completion_tokens=c,
                           latency_s=time.perf_counter() - t0, cached=False, model=self.model)
        if self.cache:
            d = resp.__dict__.copy(); d.pop("cached")
            self.cache.put(key, d)
        return resp

    # ---------- internals ----------
    def _throttle(self):
        with self._lock:
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()

    def _call_with_backoff(self, system, user, tries: int = 6):
        delay = 5.0
        for attempt in range(tries):
            try:
                return self._call(system, user)
            except requests.HTTPError as e:
                code = e.response.status_code if e.response is not None else 0
                if code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                    ra = e.response.headers.get("Retry-After") if e.response is not None else None
                    time.sleep(float(ra) if ra and ra.replace(".", "").isdigit() else delay)
                    delay = min(delay * 2, 60)
                    continue
                body = e.response.text[:300] if e.response is not None else ""
                raise LLMError(f"{self.provider} HTTP {code}: {body}") from e
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt < tries - 1:
                    time.sleep(delay); delay = min(delay * 2, 60); continue
                raise LLMError(f"{self.provider} connection error: {e}") from e
        raise LLMError("LLM retries exhausted")

    def _call(self, system: str, user: str):
        if self.provider == "gemini":
            return self._gemini(system, user)
        if self.provider == "groq":
            return self._groq(system, user)
        return self._ollama(system, user)

    def _gemini(self, system, user):
        if not config.GEMINI_API_KEY:
            raise LLMError("GEMINI_API_KEY is not set")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        gen_cfg = {"temperature": self.temperature, "maxOutputTokens": self.max_output_tokens}
        budget = os.getenv("GEMINI_THINKING_BUDGET")  # e.g. "0" to switch thinking off on 2.5-flash
        if budget not in (None, ""):
            gen_cfg["thinkingConfig"] = {"thinkingBudget": int(budget)}
        if os.getenv("GEMINI_MERGE_SYSTEM", "").lower() in ("1", "true", "yes"):
            # Some models (e.g. Gemma) reject systemInstruction -> put the rules at the top of the user turn
            body = {"contents": [{"role": "user", "parts": [{"text": system + "\n\n" + user}]}],
                    "generationConfig": gen_cfg}
        else:
            body = {"systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": gen_cfg}
        r = requests.post(url, json=body, headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=self.timeout_s)
        r.raise_for_status()
        j = r.json()
        cands = j.get("candidates") or []
        parts = (cands[0].get("content", {}).get("parts", []) if cands else [])
        text = "".join(p.get("text", "") for p in parts)
        u = j.get("usageMetadata", {})
        return text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)

    def _groq(self, system, user):
        if not config.GROQ_API_KEY:
            raise LLMError("GROQ_API_KEY is not set")
        body = {"model": self.model, "temperature": self.temperature, "max_tokens": self.max_output_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        r = requests.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                          headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"}, timeout=self.timeout_s)
        r.raise_for_status()
        j = r.json()
        u = j.get("usage", {})
        return j["choices"][0]["message"]["content"] or "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0)

    def _ollama(self, system, user):
        body = {"model": self.model, "stream": False,
                "options": {"temperature": self.temperature, "num_predict": self.max_output_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        r = requests.post(f"{config.OLLAMA_HOST}/api/chat", json=body, timeout=max(self.timeout_s, 300))
        r.raise_for_status()
        j = r.json()
        return j["message"]["content"], j.get("prompt_eval_count", 0), j.get("eval_count", 0)


class MockLLM:
    """Deterministic stand-in for tests: returns scripted outputs in order (last one repeats)."""
    provider, model = "mock", "mock"

    def __init__(self, outputs: list[str]):
        self.outputs, self.calls = list(outputs), []

    def generate(self, system: str, user: str, run_id: int = 0) -> LLMResponse:
        self.calls.append((system, user))
        i = min(len(self.calls) - 1, len(self.outputs) - 1)
        return LLMResponse(text=self.outputs[i], prompt_tokens=100, completion_tokens=20, latency_s=0.01, model="mock")
