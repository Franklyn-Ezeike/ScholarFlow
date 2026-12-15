"""Chat-completion clients for OpenAI-compatible APIs and Anthropic. API keys never leave the backend."""
from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from ..core.config import get_settings
from ..core.errors import ProviderError
from ..core.logging import get_logger

log = get_logger()


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens


@dataclass
class LLMResult:
    text: str
    usage: Usage = field(default_factory=Usage)


Message = dict[str, str]  # {"role": "user"|"assistant", "content": "..."}


class LLMClient(Protocol):
    name: str

    def complete(self, system: str, messages: list[Message], *, json_mode: bool = False,
                 max_tokens: int = 1500, temperature: float = 0.2) -> LLMResult: ...

    def stream(self, system: str, messages: list[Message], *, max_tokens: int = 1500,
               temperature: float = 0.3) -> Iterator[str | Usage]: ...


def _retryable(e: BaseException) -> bool:
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code in (408, 409, 425, 429, 500, 502, 503, 504, 529)
    return isinstance(e, httpx.TransportError)


_retry = retry(retry=retry_if_exception(_retryable), stop=stop_after_attempt(4),
               wait=wait_exponential_jitter(initial=0.5, max=10), reraise=True)


def _raise_provider(e: Exception) -> ProviderError:
    if isinstance(e, httpx.HTTPStatusError):
        return ProviderError(f"LLM provider returned HTTP {e.response.status_code}")
    return ProviderError(f"LLM provider request failed: {type(e).__name__}")


class OpenAICompatClient:
    def __init__(self, *, model: str, base_url: str, api_key: str, timeout: float = 60.0,
                 transport: httpx.BaseTransport | None = None):
        self.name, self.model = f"openai-compat:{model}", model
        self._c = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
                               headers={"Authorization": f"Bearer {api_key}"})

    def _body(self, system, messages, max_tokens, temperature, **extra):
        return {"model": self.model, "max_tokens": max_tokens, "temperature": temperature,
                "messages": [{"role": "system", "content": system}, *messages], **extra}

    @_retry
    def _complete(self, body: dict) -> dict:
        r = self._c.post("/chat/completions", json=body)
        r.raise_for_status()
        return r.json()

    def complete(self, system, messages, *, json_mode=False, max_tokens=1500, temperature=0.2) -> LLMResult:
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        try:
            data = self._complete(self._body(system, messages, max_tokens, temperature, **extra))
        except httpx.HTTPError as e:
            raise _raise_provider(e) from e
        u = data.get("usage") or {}
        return LLMResult(data["choices"][0]["message"]["content"] or "",
                         Usage(u.get("prompt_tokens", 0), u.get("completion_tokens", 0)))

    def stream(self, system, messages, *, max_tokens=1500, temperature=0.3) -> Iterator[str | Usage]:
        body = self._body(system, messages, max_tokens, temperature, stream=True,
                          stream_options={"include_usage": True})
        try:
            with self._c.stream("POST", "/chat/completions", json=body) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    ev = json.loads(payload)
                    if ev.get("usage"):
                        yield Usage(ev["usage"].get("prompt_tokens", 0), ev["usage"].get("completion_tokens", 0))
                    for ch in ev.get("choices") or []:
                        t = (ch.get("delta") or {}).get("content")
                        if t:
                            yield t
        except httpx.HTTPError as e:
            raise _raise_provider(e) from e


class AnthropicClient:
    def __init__(self, *, model: str, api_key: str, base_url: str = "https://api.anthropic.com",
                 timeout: float = 60.0, transport: httpx.BaseTransport | None = None):
        self.name, self.model = f"anthropic:{model}", model
        self._c = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
                               headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"})

    def _body(self, system, messages, max_tokens, temperature, **extra):
        return {"model": self.model, "max_tokens": max_tokens, "temperature": temperature, "system": system,
                "messages": messages, **extra}

    @_retry
    def _complete(self, body: dict) -> dict:
        r = self._c.post("/v1/messages", json=body)
        r.raise_for_status()
        return r.json()

    def complete(self, system, messages, *, json_mode=False, max_tokens=1500, temperature=0.2) -> LLMResult:
        if json_mode:
            system += "\n\nRespond with a single valid JSON object and nothing else."
        try:
            data = self._complete(self._body(system, messages, max_tokens, temperature))
        except httpx.HTTPError as e:
            raise _raise_provider(e) from e
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        u = data.get("usage") or {}
        return LLMResult(text, Usage(u.get("input_tokens", 0), u.get("output_tokens", 0)))

    def stream(self, system, messages, *, max_tokens=1500, temperature=0.3) -> Iterator[str | Usage]:
        body = self._body(system, messages, max_tokens, temperature, stream=True)
        usage = Usage()
        try:
            with self._c.stream("POST", "/v1/messages", json=body) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    ev = json.loads(line[5:].strip())
                    t = ev.get("type")
                    if t == "content_block_delta" and ev["delta"].get("type") == "text_delta":
                        yield ev["delta"]["text"]
                    elif t == "message_start":
                        usage.input_tokens = ev["message"].get("usage", {}).get("input_tokens", 0)
                    elif t == "message_delta":
                        usage.output_tokens = ev.get("usage", {}).get("output_tokens", usage.output_tokens)
            yield usage
        except httpx.HTTPError as e:
            raise _raise_provider(e) from e


_cached: LLMClient | None = None
_UNSET = object()


def get_llm() -> LLMClient | None:
    """Returns None when LLM_PROVIDER=heuristic (offline extractive mode)."""
    global _cached
    s = get_settings()
    if _cached is not None:
        return _cached
    if s.llm_provider == "heuristic":
        return None
    if _cached is None:
        if not s.llm_api_key:
            raise ProviderError(f"LLM_PROVIDER={s.llm_provider} requires LLM_API_KEY")
        if s.llm_provider == "anthropic":
            base = s.llm_base_url if "anthropic" in s.llm_base_url else "https://api.anthropic.com"
            _cached = AnthropicClient(model=s.llm_model, api_key=s.llm_api_key, base_url=base, timeout=s.llm_timeout_s)
        else:
            _cached = OpenAICompatClient(model=s.llm_model, base_url=s.llm_base_url, api_key=s.llm_api_key,
                                         timeout=s.llm_timeout_s)
    return _cached


def set_llm(c: LLMClient | None) -> None:
    global _cached
    _cached = c
