from __future__ import annotations

import asyncio
import time
from typing import List, Optional, Tuple

from .config import AppConfig


class AsyncLLMClient:
    """Thin async wrapper over OpenAI-compatible chat completion APIs."""

    def __init__(self, config: AppConfig):
        self.config = config
        self._client = None

    def _ensure_client(self):
        if self._client is None:
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(
                api_key=self.config.api_key.strip(),
                base_url=self.config.base_url.strip(),
                timeout=25.0,
                max_retries=0,
            )
        return self._client

    @property
    def ready(self) -> bool:
        return self.config.ai_ready

    async def ping(self) -> Tuple[bool, str]:
        if not self.ready:
            return False, "未配置 API"
        t0 = time.monotonic()
        try:
            client = self._ensure_client()
            await client.chat.completions.create(
                model=self.config.model.strip(),
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
            )
            return True, f"接口正常 · {time.monotonic() - t0:.1f}s"
        except Exception as exc:
            return False, f"接口异常: {type(exc).__name__}"

    async def ask(self, prompt: str, system: str = "", temperature: float = 0.3, max_tokens: int = 8192) -> str:
        if not self.ready:
            return ""
        client = self._ensure_client()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        for attempt in range(2):
            try:
                async def _stream_once() -> str:
                    stream = await client.chat.completions.create(
                        model=self.config.model.strip(),
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        stream=True,
                    )
                    parts: List[str] = []
                    async for chunk in stream:
                        delta = chunk.choices[0].delta if chunk.choices else None
                        if delta and delta.content:
                            parts.append(delta.content)
                    return "".join(parts).strip()

                content = await asyncio.wait_for(_stream_once(), timeout=90.0)
                if content:
                    return content
            except Exception:
                if attempt == 1:
                    raise
                await asyncio.sleep(1.0)
        return ""

    async def ask_many(self, prompts: List[str], system: str = "", concurrency: int = 4) -> List[str]:
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _one(p: str) -> str:
            async with sem:
                return await self.ask(p, system=system)

        return list(await asyncio.gather(*(_one(p) for p in prompts)))
