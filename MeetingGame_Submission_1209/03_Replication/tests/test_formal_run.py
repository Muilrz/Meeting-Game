import asyncio
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from meeting_game.llm import CachedClient, LLMRequest, LLMResponse, ScriptedClient
from meeting_game.runner import run_cells, specs_from_config
from meeting_game.usage import MeteredClient, SpendPause


def test_paid_usage_pause_and_resume(tmp_path):
    class Fake:
        async def complete(self, request):
            return LLMResponse("ok", "test", input_tokens=100, cached_tokens=10, output_tokens=20)

    price = dict(input=0.1, cached_input=0.01, output=0.5)
    ledger = tmp_path / "ledger.jsonl"
    request = LLMRequest("a", "test", "", "", {})

    async def check():
        meter = MeteredClient(Fake(), ledger, price, 0.000019, 2)
        cached = CachedClient(meter, tmp_path / "cache")
        await cached.complete(request)
        assert meter.spent == pytest.approx(0.0000191)
        assert (await cached.complete(request)).from_cache
        assert meter.calls == 1
        resumed = MeteredClient(Fake(), ledger, price, 0.000019, 2)
        with pytest.raises(SpendPause):
            await resumed.complete(replace(request, call_id="b"))
        assert resumed.spent == meter.spent

    asyncio.run(check())


def test_formal_paired_order(tmp_path):
    path = Path(__file__).parents[1] / "configs/or4ai_formal_public.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert config["episodes"] == 30 and config["quiz_repeats"] == 0
    assert config["require_cost_pause"] and config["interleave"]
    specs = [replace(s, output_dir=tmp_path, model="scripted", env=replace(s.env, length=2))
             for s in specs_from_config(config)]
    client = ScriptedClient(lambda r: {"action": "PRODUCE", "rationale": "offline"})
    paths = asyncio.run(run_cells(specs, range(2), client, interleave=True))
    assert paths == [s.episode_path(e) for e in range(2) for s in specs]
    assert client.calls == 2 * 9 * 4
