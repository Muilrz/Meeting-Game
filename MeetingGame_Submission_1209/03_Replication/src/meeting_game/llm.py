"""LLM access layer (Phase 1.4): provider-agnostic requests, the OpenAI client,
a scripted client for tests and dry runs, a disk cache, and answer parsing.

Every call has a unique ``call_id`` (run / condition / prompt / episode / period
/ member). The cache is keyed by it, so a crashed run resumes without paying
twice, while two agents that happen to see identical prompts still get
independent samples.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class LLMRequest:
    call_id: str
    model: str
    instructions: str  # system prompt
    input: str  # user message
    schema: dict
    schema_name: str = "decision"
    effort: str | None = "low"
    max_output_tokens: int | None = None
    # Test-only context (never sent to a provider): lets scripted clients act on
    # the true state without parsing the prompt.
    meta: dict = field(default_factory=dict, compare=False)

    def fingerprint(self) -> str:
        payload = json.dumps(
            [self.model, self.instructions, self.input, self.schema, self.effort],
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


@dataclass
class LLMResponse:
    text: str
    model: str
    response_id: str | None = None
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    latency_s: float = 0.0
    attempts: int = 1
    from_cache: bool = False


class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


# ----- OpenAI -----------------------------------------------------------------------


class OpenAIClient:
    """OpenAI Responses API with structured outputs (JSON schema).

    Retries rate limits, timeouts and server errors with exponential backoff.
    ``store=False``: responses are not kept on OpenAI's side.
    """

    def __init__(
        self,
        max_concurrency: int = 32,
        max_retries: int = 6,
        timeout_s: float = 120.0,
        api_key: str | None = None,
    ):
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=api_key or os.environ.get("OPENAI_API_KEY"), timeout=timeout_s)
        self._sem = asyncio.Semaphore(max_concurrency)
        self._max_retries = max_retries

    async def complete(self, request: LLMRequest) -> LLMResponse:
        import openai

        kwargs = dict(
            model=request.model,
            instructions=request.instructions,
            input=request.input,
            text={
                "format": {
                    "type": "json_schema",
                    "name": request.schema_name,
                    "schema": request.schema,
                    "strict": True,
                }
            },
            store=False,
            # requests sharing a system prompt can reuse its cached prefix
            prompt_cache_key=hashlib.sha256(request.instructions.encode()).hexdigest()[:32],
        )
        if request.effort is not None:
            kwargs["reasoning"] = {"effort": request.effort}
        if request.max_output_tokens is not None:
            kwargs["max_output_tokens"] = request.max_output_tokens

        retryable = (
            openai.RateLimitError,
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.InternalServerError,
        )
        async with self._sem:
            for attempt in range(1, self._max_retries + 2):
                t0 = time.perf_counter()
                try:
                    resp = await self._client.responses.create(**kwargs)
                except retryable:
                    if attempt > self._max_retries:
                        raise
                    await asyncio.sleep(min(60.0, 2.0**attempt) * (0.5 + random.random()))
                    continue
                usage = resp.usage
                in_details = getattr(usage, "input_tokens_details", None)
                out_details = getattr(usage, "output_tokens_details", None)
                return LLMResponse(
                    text=resp.output_text,
                    model=resp.model,
                    response_id=resp.id,
                    input_tokens=usage.input_tokens if usage else 0,
                    cached_tokens=getattr(in_details, "cached_tokens", 0) or 0,
                    output_tokens=usage.output_tokens if usage else 0,
                    reasoning_tokens=getattr(out_details, "reasoning_tokens", 0) or 0,
                    latency_s=time.perf_counter() - t0,
                    attempts=attempt,
                )
        raise RuntimeError("unreachable")


# ----- scripted client (tests, dry runs) --------------------------------------------


class ScriptedClient:
    """Answers with ``script(request) -> dict`` serialized as JSON. Used for
    tests and ``--dry-run``; makes no network calls."""

    def __init__(self, script: Callable[[LLMRequest], dict], model: str = "scripted"):
        self._script = script
        self._model = model
        self.calls = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls += 1
        text = json.dumps(self._script(request), ensure_ascii=False)
        return LLMResponse(text=text, model=self._model, input_tokens=len(request.input) // 4)


# ----- disk cache -------------------------------------------------------------------


class CachedClient:
    """Wraps a client; stores each response under ``cache_dir/<call_id>.json``.

    A cached entry is reused only if the request fingerprint matches, so editing
    a prompt invalidates old answers instead of silently reusing them.
    """

    def __init__(self, inner: LLMClient, cache_dir: Path):
        self._inner = inner
        self._dir = Path(cache_dir)

    def _path(self, call_id: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", call_id)
        return self._dir / f"{safe}.json"

    async def complete(self, request: LLMRequest) -> LLMResponse:
        path = self._path(request.call_id)
        fp = request.fingerprint()
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("fingerprint") == fp:
                resp = LLMResponse(**data["response"])
                resp.from_cache = True
                return resp
        resp = await self._inner.complete(request)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"fingerprint": fp, "response": asdict(resp)}, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp.replace(path)
        return resp


# ----- parsing ----------------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    action: str | None  # "PRODUCE", "COORDINATE", or None if unparseable
    rationale: str
    parse_ok: bool


_ACTION_RE = re.compile(r"\b(PRODUCE|COORDINATE)\b")


def parse_decision(text: str) -> Decision:
    """Parse the agent's JSON answer. Falls back to the last action word in the
    text if the JSON is malformed; such answers are flagged ``parse_ok=False``."""
    try:
        obj = json.loads(text)
        action = str(obj.get("action", "")).strip().upper()
        rationale = str(obj.get("rationale", "")).strip()
        if action in ("PRODUCE", "COORDINATE"):
            return Decision(action, rationale, True)
    except (json.JSONDecodeError, AttributeError):
        pass
    found = _ACTION_RE.findall(text or "")
    return Decision(found[-1] if found else None, (text or "").strip(), False)


def parse_answer(text: str) -> str | None:
    try:
        ans = str(json.loads(text).get("answer", "")).strip().upper()
        return ans if ans in ("A", "B", "C", "D") else None
    except (json.JSONDecodeError, AttributeError):
        m = re.search(r"\b([ABCD])\b", text or "")
        return m.group(1) if m else None
