"""Running LLM agents in the Meeting Game (Phase 1.4).

One *cell* = rule x information x prompt version x model x effort. Each episode
of a cell is written to its own JSONL file once finished (so a crashed run
resumes by skipping finished episodes; unfinished ones restart and replay
cached calls):

    <output_dir>/<run_id>/<rule>-<info>/<prompt_version>/ep0007.jsonl

Line types: ``episode_start`` (spec, seed, length, system prompts),
``call`` (one per agent decision: prompt, raw answer, parsed action, tokens),
``round`` (the game's RoundRecord), ``episode_end`` (totals).

Rounds with tau = 0 (no meeting possible) are played without asking the agents
(DECISIONS D-014).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import rules as R
from .arrivals import Independent
from .episode import draw_episode
from .game import GameConfig, MeetingGame, RoundRecord
from .llm import LLMClient, LLMRequest, parse_answer, parse_decision
from .productivity import Geometric
from .prompting import (
    DECISION_SCHEMA,
    QUIZ_SCHEMA,
    Info,
    observe,
    quiz_items,
    render_round,
    render_system,
)

PARSE_RETRIES = 2


@dataclass(frozen=True)
class EnvParams:
    n: int = 4
    v: float = 1.0
    decay: float = 0.5
    p: float = 0.1
    delta: float = 0.98
    length: int | None = None  # fixed episode length (long-episode runs); None = random

    def config(self, rule_name: str) -> GameConfig:
        rule = {"PC": R.pc(), "K2": R.ksv(2), "PP": R.pp()}[rule_name]
        return GameConfig(self.n, rule, Geometric(self.v, self.decay), Independent(self.p), self.delta)


@dataclass(frozen=True)
class CellSpec:
    run_id: str
    rule: str
    info: Info
    prompt_version: str
    model: str
    effort: str | None
    memory: int
    base_seed: int
    output_dir: Path
    env: EnvParams = field(default_factory=EnvParams)

    @property
    def cell(self) -> str:
        return f"{self.rule}-{self.info}/{self.prompt_version}"

    def episode_path(self, episode: int) -> Path:
        return Path(self.output_dir) / self.run_id / f"{self.rule}-{self.info}" / self.prompt_version / f"ep{episode:04d}.jsonl"

    def call_id(self, episode: int, period: int, member: int, retry: int = 0) -> str:
        suffix = f"/retry{retry}" if retry else ""
        return f"{self.run_id}/{self.cell}/ep{episode:04d}/p{period:04d}/m{member}{suffix}"


def specs_from_config(cfg: dict) -> list[CellSpec]:
    """Expand a run config (configs/*.yaml) into one spec per cell."""
    env = EnvParams(**cfg.get("env", {}))
    return [
        CellSpec(
            run_id=cfg["run_id"],
            rule=rule,
            info=info,
            prompt_version=version,
            model=cfg["model"],
            effort=cfg.get("effort"),
            memory=cfg.get("memory", 10),
            base_seed=cfg["base_seed"],
            output_dir=Path(cfg["output_dir"]),
            env=env,
        )
        for rule, info in cfg["conditions"]
        for version in cfg["prompt_versions"]
    ]


def _spec_dict(spec: CellSpec) -> dict:
    d = asdict(spec)
    d["output_dir"] = str(spec.output_dir)
    return d


async def _decide(client: LLMClient, spec: CellSpec, req: LLMRequest, episode: int, period: int, member: int):
    resp = await client.complete(req)
    decision = parse_decision(resp.text)
    retries = 0
    while decision.action is None and retries < PARSE_RETRIES:
        retries += 1
        retry_req = replace(req, call_id=spec.call_id(episode, period, member, retries))
        resp = await client.complete(retry_req)
        decision = parse_decision(resp.text)
    return resp, decision, retries


async def run_episode(
    spec: CellSpec,
    episode: int,
    client: LLMClient,
    *,
    round_progress: Callable[[], None] | None = None,
) -> Path:
    """Play one episode with LLM agents and write its log. Returns the file path."""
    path = spec.episode_path(episode)
    if path.exists():
        return path
    cfg = spec.env.config(spec.rule)
    n = cfg.n
    draw = draw_episode(spec.base_seed, episode, n, cfg.delta, length=spec.env.length)
    game = MeetingGame(cfg, draw)
    systems = [render_system(spec.prompt_version, cfg, spec.info, spec.memory, i) for i in range(n)]
    lines: list[dict] = [
        {
            "type": "episode_start",
            "spec": _spec_dict(spec),
            "episode": episode,
            "seed": list(draw.seed),
            "length": draw.length,
            "system_prompts": systems,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
    ]
    while not game.done:
        state = game.state()
        if state.tau == 0:
            votes = np.zeros(n, dtype=bool)  # no meeting possible: agents are not asked
        else:
            reqs = []
            for i in range(n):
                obs = observe(cfg, state, game.history, i, spec.info, spec.memory)
                reqs.append(
                    LLMRequest(
                        call_id=spec.call_id(episode, state.period, i),
                        model=spec.model,
                        instructions=systems[i],
                        input=render_round(spec.prompt_version, obs),
                        schema=DECISION_SCHEMA,
                        effort=spec.effort,
                        meta={"issues": state.issues.tolist(), "tau": state.tau, "member": i},
                    )
                )
            results = await asyncio.gather(
                *(_decide(client, spec, r, episode, state.period, i) for i, r in enumerate(reqs))
            )
            votes = np.zeros(n, dtype=bool)
            for i, (req, (resp, dec, retries)) in enumerate(zip(reqs, results)):
                valid = dec.action is not None
                votes[i] = dec.action == "COORDINATE"
                lines.append(
                    {
                        "type": "call",
                        "call_id": req.call_id,
                        "period": state.period,
                        "tau": state.tau,
                        "member": i,
                        "issues": state.issues.tolist(),
                        "user_prompt": req.input,
                        "response_text": resp.text,
                        "action": dec.action if valid else "PRODUCE",
                        "action_valid": valid,
                        "parse_ok": dec.parse_ok,
                        "parse_retries": retries,
                        "rationale": dec.rationale,
                        "model": resp.model,
                        "response_id": resp.response_id,
                        "input_tokens": resp.input_tokens,
                        "cached_tokens": resp.cached_tokens,
                        "output_tokens": resp.output_tokens,
                        "reasoning_tokens": resp.reasoning_tokens,
                        "latency_s": round(resp.latency_s, 3),
                        "attempts": resp.attempts,
                        "from_cache": resp.from_cache,
                    }
                )
        record = game.step(votes)
        lines.append({"type": "round", "forced": state.tau == 0, **record.as_dict()})
        if round_progress is not None:
            round_progress()
    lines.append(
        {
            "type": "episode_end",
            "periods": len(game.history),
            "team_output": float(sum(r.welfare for r in game.history)),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    with tmp.open("w", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    tmp.replace(path)
    return path


async def run_cells(
    specs: Sequence[CellSpec],
    episodes: Iterable[int],
    client: LLMClient,
    episode_concurrency: int = 16,
    progress=None,
    *,
    round_progress: Callable[[], None] | None = None,
    interleave: bool = False,
) -> list[Path]:
    """Run every (cell, episode). Finished episodes are skipped."""
    sem = asyncio.Semaphore(episode_concurrency)
    episodes = tuple(episodes)
    jobs = ([(s, e) for e in episodes for s in specs] if interleave
            else [(s, e) for s in specs for e in episodes])

    async def one(spec: CellSpec, e: int) -> Path:
        async with sem:
            path = await run_episode(spec, e, client, round_progress=round_progress)
            if progress is not None:
                progress(spec, e)
            return path

    return list(await asyncio.gather(*(one(s, e) for s, e in jobs)))


# ----- loading logs -----------------------------------------------------------------


def _record(d: dict) -> RoundRecord:
    return RoundRecord(
        period=d["period"],
        tau=d["tau"],
        issues=np.array(d["issues"], dtype=int),
        votes=np.array(d["votes"], dtype=bool),
        outcome=d["outcome"] == "C",
        payoffs=np.array(d["payoffs"], dtype=float),
        arrivals=np.array(d["arrivals"], dtype=int),
    )


def load_episode(path: Path) -> tuple[dict, list[RoundRecord], list[dict]]:
    """Returns (episode_start line, round records, call lines)."""
    start, records, calls = None, [], []
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["type"] == "episode_start":
                start = d
            elif d["type"] == "round":
                records.append(_record(d))
            elif d["type"] == "call":
                calls.append(d)
    return start, records, calls


def load_run(root: Path) -> tuple[dict[tuple[str, int], list[RoundRecord]], pd.DataFrame]:
    """All finished episodes under ``root``: episodes keyed by (cell, episode),
    and one DataFrame row per agent call."""
    episodes, rows = {}, []
    for path in sorted(Path(root).rglob("ep*.jsonl")):
        start, records, calls = load_episode(path)
        spec = start["spec"]
        key = (f"{spec['rule']}-{spec['info']}/{spec['prompt_version']}", start["episode"])
        episodes[key] = records
        for c in calls:
            rows.append({"cell": key[0], "episode": key[1], "rule": spec["rule"], "info": spec["info"],
                         "prompt_version": spec["prompt_version"], "model_requested": spec["model"],
                         "effort": spec["effort"], **{k: v for k, v in c.items() if k != "type"}})
    return episodes, pd.DataFrame(rows)


# ----- comprehension quiz -----------------------------------------------------------


async def run_quiz(
    spec: CellSpec, client: LLMClient, repeats: int = 50, member: int = 0
) -> pd.DataFrame:
    """Ask every quiz question ``repeats`` times under the cell's system prompt.
    Returns one row per answer with correctness (DECISIONS D-009)."""
    cfg = spec.env.config(spec.rule)
    system = render_system(spec.prompt_version, cfg, spec.info, spec.memory, member)
    items = quiz_items(spec.prompt_version, cfg.rule, spec.info)
    reqs = [
        (item, LLMRequest(
            call_id=f"{spec.run_id}/quiz/{spec.cell}/{item.id}/r{r:03d}",
            model=spec.model, instructions=system, input=item.message,
            schema=QUIZ_SCHEMA, schema_name="quiz_answer", effort=spec.effort,
            meta={"quiz_id": item.id, "correct": item.correct},
        ))
        for item in items for r in range(repeats)
    ]  # fmt: skip
    resps = await asyncio.gather(*(client.complete(req) for _, req in reqs))
    rows = []
    for (item, req), resp in zip(reqs, resps):
        ans = parse_answer(resp.text)
        rows.append({"cell": spec.cell, "model": resp.model, "question": item.id, "topic": item.topic,
                     "answer": ans, "correct": item.correct, "is_correct": ans == item.correct,
                     "input_tokens": resp.input_tokens, "output_tokens": resp.output_tokens,
                     "reasoning_tokens": resp.reasoning_tokens})
    return pd.DataFrame(rows)
