"""Pause new billable calls based on cumulative reported token use for one run."""
import asyncio
import json
import math
from pathlib import Path

from .llm import LLMClient, LLMRequest, LLMResponse


class SpendPause(RuntimeError):
    pass


class MeteredClient:
    """Place *inside* CachedClient so cache replays never add to the ledger."""

    def __init__(self, inner: LLMClient, ledger: Path, price: dict, pause: float, concurrency: int):
        if not math.isfinite(pause) or pause <= 0 or concurrency < 1:
            raise ValueError("Use a positive finite threshold and concurrency")
        self.inner = inner
        self.ledger = ledger
        self.price = price
        self.pause = pause
        self.sem = asyncio.Semaphore(concurrency)
        self.active = 0
        self.idle = asyncio.Event()
        self.idle.set()
        self.spent = 0.0
        self.calls = 0
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        if self.ledger.exists():
            with self.ledger.open(encoding="utf-8") as stream:
                for line in stream:
                    self.spent += json.loads(line)["usd"]
                    self.calls += 1

    async def complete(self, request: LLMRequest) -> LLMResponse:
        async with self.sem:
            if self.spent >= self.pause:
                await self.idle.wait()
                raise SpendPause(f"Paused at estimated USD {self.spent:.4f}. Resume with the same run ID.")
            self.active += 1
            self.idle.clear()
            try:
                response = await self.inner.complete(request)
            finally:
                self.active -= 1
                if not self.active:
                    self.idle.set()
            cached = response.cached_tokens
            uncached = response.input_tokens - cached
            usd = (uncached * self.price["input"] + cached * self.price["cached_input"]
                   + response.output_tokens * self.price["output"]) / 1e6
            record = dict(call_id=request.call_id, model=response.model, uncached=uncached,
                          cached=cached, output=response.output_tokens, usd=usd)
            with self.ledger.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")
            self.spent += usd
            self.calls += 1
            return response
