import httpx
import pytest

from app import llm as llm_mod
from app.config import Settings
from app.llm import GroqProvider, LLMError, parse_json_object


def settings(**kw):
    s = Settings()
    s.groq_api_key = "k"
    s.llm_max_retries = 2
    for k, v in kw.items():
        setattr(s, k, v)
    return s


class Resp:
    def __init__(self, code, body=None, headers=None):
        self.status_code, self._b, self.headers, self.text = code, body or {}, headers or {}, str(body)

    def json(self):
        return self._b


OK = {"model": "m", "choices": [{"message": {"content": "{\"a\": 1}"}}], "usage": {"prompt_tokens": 11, "completion_tokens": 7}}


def test_retries_on_429_then_succeeds_and_reports_usage(monkeypatch):
    seq = [Resp(429, headers={"retry-after": "0"}), Resp(503), Resp(200, OK)]
    monkeypatch.setattr(httpx, "post", lambda *a, **k: seq.pop(0))
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    r = GroqProvider(settings()).complete_json("sys", "user")
    assert (r.input_tokens, r.output_tokens, r.retries) == (11, 7, 2)


def test_gives_up_after_bounded_retries(monkeypatch):
    calls = []
    monkeypatch.setattr(httpx, "post", lambda *a, **k: calls.append(1) or Resp(429))
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    with pytest.raises(LLMError):
        GroqProvider(settings()).complete_json("s", "u")
    assert len(calls) == 3  # initial + 2 retries, never unbounded


def test_non_retryable_error_fails_fast(monkeypatch):
    calls = []
    monkeypatch.setattr(httpx, "post", lambda *a, **k: calls.append(1) or Resp(401, {"error": "bad key"}))
    with pytest.raises(LLMError, match="rejected"):
        GroqProvider(settings()).complete_json("s", "u")
    assert len(calls) == 1


def test_missing_key_raises_without_network(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("network call without key"))
    with pytest.raises(LLMError):
        GroqProvider(settings(groq_api_key="")).complete_json("s", "u")


@pytest.mark.parametrize("text,ok", [('{"a":1}', True), ('```json\n{"a":1}\n```', True), ('Sure! {"a": 1} hope that helps', True),
                                      ("no json", False), ("[1,2]", False), ('{"a": ', False)])
def test_parse_json_object(text, ok):
    if ok:
        assert parse_json_object(text) == {"a": 1}
    else:
        with pytest.raises(LLMError):
            parse_json_object(text)
