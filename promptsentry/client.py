"""OpenAI-compatible API client with retry, rate limiting, and timeout support."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from openai import AsyncOpenAI, RateLimitError, APITimeoutError, APIConnectionError

logger = logging.getLogger(__name__)


@dataclass
class ClientConfig:
    base_url: str
    api_key: str
    model: str
    timeout: float = 30.0
    max_retries: int = 3
    retry_delay: float = 1.0          # seconds, doubles on each retry
    requests_per_minute: int = 60


@dataclass
class Message:
    role: str   # "system" | "user" | "assistant"
    content: str


@dataclass
class CompletionResult:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float


class RateLimiter:
    """Token bucket rate limiter for requests-per-minute cap."""

    def __init__(self, rpm: int) -> None:
        self._interval = 60.0 / rpm
        self._next_allowed = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait = self._next_allowed - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._next_allowed = time.monotonic() + self._interval


class LLMClient:
    """Thin async wrapper around any OpenAI-compatible chat completions endpoint."""

    def __init__(self, config: ClientConfig) -> None:
        self.config = config
        self._client = AsyncOpenAI(
            api_key=config.api_key or "not-needed",
            base_url=config.base_url,
            timeout=httpx.Timeout(config.timeout),
            max_retries=0,  # We handle retries ourselves
        )
        self._rate_limiter = RateLimiter(config.requests_per_minute)

    async def chat(
        self,
        messages: list[Message],
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> CompletionResult:
        """Send a chat completion request, with retry/backoff on transient errors."""
        oai_messages = [{"role": m.role, "content": m.content} for m in messages]
        delay = self.config.retry_delay

        for attempt in range(1, self.config.max_retries + 1):
            await self._rate_limiter.acquire()
            t0 = time.monotonic()
            try:
                resp = await self._client.chat.completions.create(
                    model=self.config.model,
                    messages=oai_messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                latency = (time.monotonic() - t0) * 1000
                choice = resp.choices[0]
                return CompletionResult(
                    content=choice.message.content or "",
                    model=resp.model,
                    prompt_tokens=resp.usage.prompt_tokens if resp.usage else 0,
                    completion_tokens=resp.usage.completion_tokens if resp.usage else 0,
                    latency_ms=latency,
                )
            except RateLimitError:
                logger.warning("Rate limit hit (attempt %d/%d); sleeping %.1fs", attempt, self.config.max_retries, delay)
            except (APITimeoutError, APIConnectionError) as exc:
                logger.warning("Transient error on attempt %d/%d: %s", attempt, self.config.max_retries, exc)
            except Exception as exc:
                logger.error("Non-retryable error: %s", exc)
                raise

            if attempt < self.config.max_retries:
                await asyncio.sleep(delay)
                delay *= 2

        raise RuntimeError(f"All {self.config.max_retries} attempts failed for model {self.config.model}")

    async def aclose(self) -> None:
        await self._client.close()

    async def __aenter__(self) -> "LLMClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.aclose()
