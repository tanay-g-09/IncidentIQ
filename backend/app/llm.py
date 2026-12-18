"""LLM provider adapter. Groq (OpenAI-compatible) by default; swap by implementing `LLMProvider`."""
import json
import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from .config import Settings


class LLMError(Exception):
    """Provider unavailable, rate-limited beyond retries, or returned unusable output."""


@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    retries: int
    latency_ms: int


class LLMProvider(Protocol):
    name: str
    model: str

    def available(self) -> bool: ...
    def complete_json(self, system: str, user: str) -> LLMResult: ...


class GroqProvider:
    name = "groq"

    def __init__(self, settings: Settings):
        self.s = settings
        self.model = settings.llm_model

    def available(self) -> bool:
        return bool(self.s.groq_api_key)

    def complete_json(self, system: str, user: str) -> LLMResult:
        if not self.available():
            raise LLMError("GROQ_API_KEY is not configured")
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.1,
            "max_tokens": self.s.llm_max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {self.s.groq_api_key}"}
        retries = 0
        start = time.monotonic()
        last_err = "unknown error"
        for attempt in range(self.s.llm_max_retries + 1):
            try:
                r = httpx.post(f"{self.s.llm_base_url}/chat/completions", json=body, headers=headers,
                               timeout=self.s.llm_timeout_s)
            except httpx.HTTPError as e:
                last_err = f"network error: {type(e).__name__}"
            else:
                if r.status_code == 200:
                    data = r.json()
                    usage = data.get("usage") or {}
                    return LLMResult(
                        text=data["choices"][0]["message"]["content"], model=data.get("model", self.model),
                        input_tokens=usage.get("prompt_tokens"), output_tokens=usage.get("completion_tokens"),
                        retries=retries, latency_ms=int((time.monotonic() - start) * 1000),
                    )
                last_err = f"HTTP {r.status_code}"
                if r.status_code not in (408, 429, 500, 502, 503, 504):
                    raise LLMError(f"Provider rejected the request ({last_err}): {r.text[:200]}")
                retry_after = r.headers.get("retry-after")
                if retry_after and retry_after.replace(".", "", 1).isdigit():
                    time.sleep(min(float(retry_after), 20))
                    retries += 1
                    continue
            if attempt < self.s.llm_max_retries:
                retries += 1
                time.sleep(min(2 ** attempt, 8))  # bounded exponential backoff
        raise LLMError(f"Provider unavailable after {retries} retries ({last_err})")


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def parse_json_object(text: str) -> dict:
    t = _FENCE.sub("", text.strip())
    try:
        obj = json.loads(t)
    except json.JSONDecodeError:
        s, e = t.find("{"), t.rfind("}")
        if s == -1 or e <= s:
            raise LLMError("Model did not return JSON")
        try:
            obj = json.loads(t[s:e + 1])
        except json.JSONDecodeError as ex:
            raise LLMError(f"Model returned malformed JSON: {ex.msg}")
    if not isinstance(obj, dict):
        raise LLMError("Model JSON was not an object")
    return obj
