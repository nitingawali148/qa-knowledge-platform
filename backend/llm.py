"""OpenAI-compatible chat calls with a provider fallback chain.

Every provider in config.settings.providers speaks the OpenAI chat-completions
protocol (Groq, Gemini's /openai endpoint, NVIDIA NIM, Cohere's compatibility
API, Mistral), so one client class covers the whole chain. Links without an API
key are skipped, so a chain with only GROQ_API_KEY set behaves as a
single-provider setup.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass

from openai import (APIConnectionError, APITimeoutError, BadRequestError, InternalServerError, OpenAI,
                    RateLimitError)

from config import ProviderSpec, settings

log = logging.getLogger("qa.llm")

_clients: dict[str, OpenAI] = {}
_clients_lock = threading.Lock()

# Provider cooldowns: after a 429/503 a link is skipped until it is likely to work again,
# so a provider that is out of quota costs one failed call, not one per metric.
_cooldown_until: dict[str, float] = {}
_cooldown_lock = threading.Lock()
MAX_COOLDOWN_S = 15 * 60
_RETRY_IN = re.compile(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", re.I)
_THINK = re.compile(r"<think>.*?</think>", re.S)
# A model stuck in a repetition loop (seen: a table separator of thousands of "-").
# No real answer repeats one character 300 times, so treat it as a provider failure.
_DEGENERATE = re.compile(r"(\S)\1{299,}")


def _retry_after_seconds(err: Exception, default: float) -> float:
    response = getattr(err, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    m = _RETRY_IN.search(str(err))
    if m and any(m.groups()):
        h, mi, s = (float(g) if g else 0.0 for g in m.groups())
        return h * 3600 + mi * 60 + s
    return default


def _cool_down(spec: ProviderSpec, err: Exception) -> None:
    if isinstance(err, RateLimitError):
        seconds = _retry_after_seconds(err, 60)
    elif isinstance(err, (InternalServerError, APIConnectionError, APITimeoutError)):
        seconds = 30
    else:
        return
    seconds = min(max(seconds, 5), MAX_COOLDOWN_S)
    with _cooldown_lock:
        _cooldown_until[spec.key] = max(_cooldown_until.get(spec.key, 0), time.time() + seconds)
    log.info("cooling down %s for %.0fs (%s)", spec.display, seconds, type(err).__name__)


def cooldown_remaining(spec: ProviderSpec) -> float:
    with _cooldown_lock:
        return max(0.0, _cooldown_until.get(spec.key, 0) - time.time())


def chain() -> list[ProviderSpec]:
    """Configured providers in fallback order, with cooled-down links moved to the end.

    Cooled-down links are still tried last rather than dropped, so a stale
    cooldown can never make a request fail outright.
    """
    active = settings.active_providers
    ready = [p for p in active if cooldown_remaining(p) == 0]
    cooling = [p for p in active if cooldown_remaining(p) > 0]
    return ready + cooling


def position(spec: ProviderSpec) -> int:
    return next(i for i, p in enumerate(settings.active_providers) if p.key == spec.key)


class AllProvidersFailed(RuntimeError):
    """Raised when every configured provider in the chain errored."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("All judge/generation providers failed: " + " | ".join(errors))


class NoProvidersConfigured(RuntimeError):
    pass


def client_for(spec: ProviderSpec) -> OpenAI:
    with _clients_lock:
        client = _clients.get(spec.key)
        if client is None:
            client = OpenAI(
                base_url=spec.base_url,
                api_key=spec.api_key,
                timeout=settings.llm_timeout_s,
                max_retries=0,  # the fallback chain is the retry strategy
            )
            _clients[spec.key] = client
        return client


def complete(spec: ProviderSpec, messages: list[dict], *, json_mode: bool = False,
             temperature: float = 0.0, max_tokens: int = 4096) -> str:
    """One chat completion against one provider. Raises on any failure or empty output."""
    client = client_for(spec)
    kwargs: dict = {"model": spec.model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if json_mode and spec.json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        try:
            resp = client.chat.completions.create(**kwargs)
        except BadRequestError as e:
            # Some providers reject response_format / temperature; retry once without them.
            if "response_format" not in kwargs and "temperature" not in kwargs:
                raise
            kwargs.pop("response_format", None)
            kwargs.pop("temperature", None)
            log.info("%s rejected optional params (%s); retrying without them", spec.display, e)
            resp = client.chat.completions.create(**kwargs)
    except Exception as e:
        _cool_down(spec, e)
        raise
    if not resp.choices:
        raise RuntimeError(f"{spec.display} returned no choices")
    text = _THINK.sub("", resp.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError(f"{spec.display} returned an empty message")
    if _DEGENERATE.search(text):
        raise RuntimeError(f"{spec.display} returned degenerate output (one character repeated 300+ times)")
    return text


@dataclass
class ChatResult:
    text: str
    provider: str  # "primary" or "<key>/<model> (fallback)"
    latency_ms: int


def provider_label(spec: ProviderSpec) -> str:
    """'primary' for the first configured link, else '<key>/<model> (fallback)'."""
    return "primary" if position(spec) == 0 else f"{spec.display} (fallback)"


def chat(messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 4096) -> ChatResult:
    """Generate text, walking the fallback chain until one provider succeeds."""
    links = chain()
    if not links:
        raise NoProvidersConfigured(
            "No LLM provider configured. Set GROQ_API_KEY (or another provider key) in .env."
        )
    errors: list[str] = []
    for spec in links:
        started = time.perf_counter()
        try:
            text = complete(spec, messages, temperature=temperature, max_tokens=max_tokens)
            return ChatResult(text, provider_label(spec), int((time.perf_counter() - started) * 1000))
        except Exception as e:  # noqa: BLE001 - any provider error moves to the next link
            msg = f"{spec.display}: {type(e).__name__}: {str(e)[:300]}"
            log.warning("chat fallback - %s", msg)
            errors.append(msg)
    raise AllProvidersFailed(errors)
