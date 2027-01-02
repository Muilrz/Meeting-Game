"""Audit the formal public run offline. Compute paired contrasts only once complete."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from meeting_game.episode import draw_episode
from meeting_game.game import MeetingGame
from meeting_game.prompting import observe, render_round, render_system
from meeting_game.runner import specs_from_config

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/or4ai_formal_public.yaml"
GOAL = {"en_v1": "N", "en_v1_self": "S", "en_v1_team": "T"}
K = {"PC": 1, "K2": 2, "PP": 4}


def check(condition, path):
    if not condition:
        raise ValueError(f"Invalid episode: {path}")


def audit_episode(spec, e, fb=None, clear_peer_counts=None):
    path = spec.episode_path(e)
    with path.open(encoding="utf-8") as f:
        rows = list(map(json.loads, f))
    first, last = rows[0], rows[-1]
    cfg = spec.env.config(spec.rule)
    draw = draw_episode(spec.base_seed, e, cfg.n, cfg.delta)
    check(first["type"] == "episode_start" and last["type"] == "episode_end", path)
    check(first["seed"] == list(draw.seed) and first["episode"] == e, path)
    check(first["length"] == last["periods"] == draw.length, path)
    for key in ("run_id", "info", "prompt_version", "rule", "effort", "model", "memory"):
        check(first["spec"][key] == getattr(spec, key), path)
    check(first["system_prompts"] == [render_system(spec.prompt_version, cfg, spec.info, spec.memory, i)
                                      for i in range(cfg.n)], path)
    game = MeetingGame(cfg, draw)
    pending = {}
    stats = Counter()
    k = K[spec.rule]
    for row in rows[1:-1]:
        if row["type"] == "call":
            m = row["member"]
            check(m not in pending and row["call_id"] == spec.call_id(e, row["period"], m), path)
            pending[m] = row
            stats["invalid"] += int(not row["action_valid"])
            stats["parse_fail"] += int(not row["parse_ok"])
            stats["retries"] += row["parse_retries"]
            stats["calls"] += 1
            stats["model_mismatch"] += int(row["model"] != spec.model)
            continue
        state = game.state()
        forced = state.tau == 0
        check(row["type"] == "round" and row["forced"] == forced, path)
        check(set(pending) == (set() if forced else set(range(cfg.n))), path)
        votes = [False] * cfg.n
        for i, c in pending.items():
            check((c["period"], c["tau"], c["issues"]) == (state.period, state.tau, state.issues.tolist()), path)
            obs = observe(cfg, state, game.history, i, spec.info, spec.memory)
            check(c["user_prompt"] == render_round(spec.prompt_version, obs), path)
            if spec.info == "private":
                check(obs.issues is None and all(h.issues is None for h in obs.history), path)
                check("issues of each member" not in c["user_prompt"] and "issues at start:" not in c["user_prompt"], path)
            votes[i] = c["action"] == "COORDINATE"
            if (clear_peer_counts is not None and spec.info == "public" and k in (1, 4)
                    and c["action_valid"] and state.issues[i] == 0 and state.issues.sum() > 0):
                key = k, GOAL[spec.prompt_version]
                clear_peer_counts[key, "eligible"] += 1
                clear_peer_counts[key, "yes"] += int(votes[i])
        pending.clear()
        record = game.step(votes)
        check(row == {"type": "round", "forced": forced, **record.as_dict()}, path)
        check(record.outcome == (not forced and sum(votes) >= k), path)
        stats["meetings"] += int(record.outcome)
        stats["yes"] += sum(votes)
        if not forced:
            stats[f"votes_{sum(votes)}"] += 1
            if fb is not None:
                needed = bool(fb.prescribes_coordination(record.issues, record.tau))
                stats["needed"] += int(needed)
                stats["miss"] += int(needed and not record.outcome)
                stats["early"] += int(record.outcome and not needed)
    check(not pending and game.done, path)
    check(last["team_output"] == sum(r.welfare for r in game.history), path)
    return dict(goal=GOAL[spec.prompt_version], k=k, episode=e, length=draw.length,
                output=last["team_output"], **{name: stats[name] for name in [
                    "invalid", "parse_fail", "retries", "model_mismatch", "calls", "yes", "meetings",
                    "needed", "miss", "early", *[f"votes_{i}" for i in range(5)]]})


def contrasts(y):
    r = y["N", 2] - y["N", 1]
    g = y["T", 1] - y["N", 1]
    h = y["T", 2] - y["T", 1]
    return {"R": r, "G": g, "D": r-g, "H": h, "interaction": h-r,
            "N_K2_minus_PP": y["N", 2] - y["N", 4]}


def paired(df):
    wide = df.pivot(index="episode", columns=["goal", "k"], values="output")
    lengths = df.groupby("episode").length.first().to_numpy()
    rng = np.random.default_rng(30001)
    ix = rng.integers(0, len(lengths), (10000, len(lengths)))
    group = {col: wide[col].to_numpy() for col in wide}
    total = contrasts({col: x.sum()/lengths.sum() for col, x in group.items()})
    avg = contrasts({col: (x/lengths).mean() for col, x in group.items()})
    boot = contrasts({col: x[ix].sum(axis=1)/lengths[ix].sum(axis=1) for col, x in group.items()})
    return pd.DataFrame([dict(contrast=key, estimate=v, low=np.quantile(boot[key], .025),
                              high=np.quantile(boot[key], .975), episode_equal=avg[key])
                         for key, v in total.items()])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["output_dir"] = ROOT / config["output_dir"]
    specs = specs_from_config(config)
    expected = [(s, e) for s in specs for e in range(config["episodes"])]
    ready = [(s, e) for s, e in expected if s.episode_path(e).exists()]
    fb = None
    if not args.check_only:
        if len(ready) != len(expected):
            raise SystemExit("Run incomplete. Use --check-only to validate finished logs.")
        from meeting_game.counterfactual import first_best_reference
        fb = first_best_reference(specs[0].env.config("PC"), 6)
    clear = Counter()
    df = pd.DataFrame([audit_episode(s, e, fb, clear) for s, e in ready])
    print(f"Verified {len(df)} / {len(expected)} episodes.")
    if df.empty:
        return
    print(df[["length", "calls", "invalid", "parse_fail", "retries", "model_mismatch"]].sum().to_dict())
    if args.check_only:
        return
    out = ROOT / "results" / config["run_id"]
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for k in (1, 4):
        for goal in ("S", "N", "T"):
            n = clear[(k, goal), "eligible"]
            yes = clear[(k, goal), "yes"]
            rows.append(dict(k=k, goal=goal, eligible=n, yes=yes, share=yes/n if n else np.nan))
    pd.DataFrame(rows).to_csv(out / "no_own_peer_issues.csv", index=False)
    df.to_csv(out / "episodes.csv", index=False)
    cells = df.drop(columns="episode").groupby(["goal", "k"]).sum()
    cells["output_per_round"] = cells.output / cells.length
    cells["meeting_rate"] = cells.meetings / cells.length
    cells["yes_rate"] = cells.yes / (cells.calls - cells.invalid)
    cells["early_rate"] = cells.early / cells.meetings
    cells["miss_rate"] = cells.miss / cells.needed
    cells.to_csv(out / "cells.csv")
    effects = paired(df)
    effects.to_csv(out / "contrasts.csv", index=False)
    print(cells.iloc[:, -5:].round(5))
    print(effects.round(5))


if __name__ == "__main__":
    main()
