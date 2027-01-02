"""Run an LLM experiment from a config: comprehension quiz, then episodes.

    uv run python scripts/run_experiment.py --config configs/or4ai_formal_public.yaml --dry-run
    uv run python scripts/run_experiment.py --config configs/or4ai_formal_public.yaml          # estimate only
    uv run python scripts/run_experiment.py --config configs/or4ai_formal_public.yaml --yes    # spend money

--dry-run uses a scripted agent (no network, no cost) and writes under
data/raw/dryrun/. A real run needs OPENAI_API_KEY in .env, prints the expected
number of calls and cost, and only calls the API with --yes. Finished episodes
are skipped, so an interrupted run can simply be restarted.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
from dataclasses import replace
from pathlib import Path
from time import monotonic

import pandas as pd
import yaml
from dotenv import load_dotenv

from meeting_game.episode import draw_episode
from meeting_game.llm import CachedClient, LLMRequest, OpenAIClient, ScriptedClient
from meeting_game.prompting import load_quiz
from meeting_game.runner import load_run, run_cells, run_quiz, specs_from_config
from meeting_game.usage import MeteredClient, SpendPause

ROOT = Path(__file__).resolve().parents[1]
# rough per-call token assumptions for the estimate (replaced by observed usage)
EST_INPUT, EST_OUTPUT = 1400, 600
SHARE_ASKED = 0.85  # share of periods with tau >= 1, where agents are asked
PROGRESS_INTERVAL_S = 15


def scripted_agent(req: LLMRequest) -> dict:
    """Dry-run stand-in: answers quiz questions correctly; in the game, asks for
    a meeting when it has an issue, with a little noise."""
    if "correct" in req.meta:
        return {"answer": req.meta["correct"]}
    own = req.meta["issues"][req.meta["member"]]
    coordinate = own > 0 if random.random() > 0.1 else own == 0
    return {
        "rationale": f"I have {own} unresolved issue(s).",
        "action": "COORDINATE" if coordinate else "PRODUCE",
    }


def estimate(cfg: dict, specs) -> tuple[int, int, float]:
    env = specs[0].env
    total_periods = sum(
        draw_episode(cfg["base_seed"], episode, env.n, env.delta, length=env.length).length
        for episode in range(cfg["episodes"])
    )
    game_calls = round(len(specs) * total_periods * SHARE_ASKED * env.n)
    quiz_calls = len(specs) * len(load_quiz()) * cfg.get("quiz_repeats", 0)
    price = cfg.get("price", {"input": 0, "output": 0})
    per_call = (EST_INPUT * price["input"] + EST_OUTPUT * price["output"]) / 1e6
    return game_calls, quiz_calls, (game_calls + quiz_calls) * per_call


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="actually call the API")
    ap.add_argument("--episodes", type=int, help="override the number of episodes per cell")
    ap.add_argument("--skip-quiz", action="store_true")
    ap.add_argument("--pause-usd", type=float, help="pause new calls at this estimated cumulative spend")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.episodes is not None:
        cfg["episodes"] = args.episodes
    if args.dry_run:
        cfg["output_dir"] = str(ROOT / "data" / "raw" / "dryrun")
    else:
        cfg["output_dir"] = str(ROOT / cfg["output_dir"])
    specs = specs_from_config(cfg)

    game_calls, quiz_calls, cost = estimate(cfg, specs)
    print(f"run {cfg['run_id']}: {len(specs)} cells x {cfg['episodes']} episodes, model {cfg['model']}, effort {cfg.get('effort')}")
    print(f"expected calls: ~{game_calls:,} game + {quiz_calls:,} quiz; rough cost ~${cost:,.2f}")

    meter = None
    if args.dry_run:
        client = ScriptedClient(scripted_agent)
        specs = [replace(s, model="scripted") for s in specs]
    else:
        load_dotenv(ROOT / ".env")
        if not args.yes:
            print("estimate only; rerun with --yes to call the API")
            return
        if cfg.get("require_cost_pause") and args.pause_usd is None:
            ap.error("This run requires --pause-usd with the cumulative USD threshold")
        concurrency = cfg.get("max_concurrency", 16)
        api = OpenAIClient(max_concurrency=concurrency)
        if args.pause_usd is not None:
            ledger = ROOT / ".cache" / "usage" / (cfg["run_id"] + ".jsonl")
            meter = MeteredClient(api, ledger, cfg["price"], args.pause_usd, concurrency)
        client = CachedClient(meter or api, ROOT / ".cache" / "llm" / cfg["run_id"])

    out_root = Path(cfg["output_dir"]) / cfg["run_id"]

    async def go() -> None:
        if not args.skip_quiz and cfg.get("quiz_repeats", 0) > 0:
            frames = [await run_quiz(s, client, cfg["quiz_repeats"]) for s in specs]
            quiz = pd.concat(frames, ignore_index=True)
            out_root.mkdir(parents=True, exist_ok=True)
            quiz.to_csv(out_root / "quiz.csv", index=False)
            acc = quiz.groupby(["cell", "question"]).is_correct.mean().unstack(0)
            print("\nquiz accuracy by question and cell:\n", acc.round(2).to_string())
        episodes = range(cfg["episodes"])
        total = len(specs) * len(episodes)
        finished = {
            spec.episode_path(e)
            for spec in specs
            for e in episodes
            if spec.episode_path(e).exists()
        }
        rounds_processed = 0
        started = monotonic()

        def progress(spec, e):
            finished.add(spec.episode_path(e))

        def round_progress():
            nonlocal rounds_processed
            rounds_processed += 1

        def report():
            elapsed = int(monotonic() - started)
            spend = f" | cumulative calls: {meter.calls:,}, estimated USD {meter.spent:.4f}" if meter else ""
            print(
                f"[{elapsed}s] episodes saved: {len(finished)}/{total}"
                f" | rounds processed this session: {rounds_processed:,}{spend}",
                flush=True,
            )

        report()
        task = asyncio.create_task(
            run_cells(
                specs,
                episodes,
                client,
                cfg.get("episode_concurrency", 16),
                progress,
                round_progress=round_progress,
                interleave=cfg.get("interleave", False),
            )
        )
        while not task.done():
            completed, _ = await asyncio.wait({task}, timeout=PROGRESS_INTERVAL_S)
            if not completed:
                report()
        await task
        report()

    try:
        asyncio.run(go())
    except SpendPause as exc:
        raise SystemExit(str(exc)) from None

    episodes, calls = load_run(out_root)
    print(f"\nfinished episodes: {len(episodes)}; agent calls logged: {len(calls)}")
    if len(calls):
        tok = calls[["input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens"]].sum()
        print("tokens:", tok.to_dict())
        print("action valid share:", round(calls.action_valid.mean(), 4),
              "| parse ok share:", round(calls.parse_ok.mean(), 4))


if __name__ == "__main__":
    sys.exit(main())
