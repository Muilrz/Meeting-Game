"""Shared helpers for the independent re-analysis of batch 03 (Claude).

Everything here builds on the project's environment / DP code in
``src/meeting_game`` (Phase 1.1-1.3). Nothing reads the earlier Codex analysis
outputs under ``results/`` or ``scripts/analyze_* / task3_*``.
"""

from __future__ import annotations

import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from meeting_game import rules as R
from meeting_game.arrivals import Independent
from meeting_game.counterfactual import equilibrium_reference, first_best_reference
from meeting_game.episode import draw_episode
from meeting_game.game import GameConfig
from meeting_game.productivity import Geometric
from meeting_game.runner import load_episode

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "phase1_6_batch03_luna_en_v1"
OUT = Path(__file__).resolve().parent / "results"
CELLS = ["PC-private", "PC-public", "PP-private", "PP-public"]

N, V, DECAY, P, DELTA = 4, 1.0, 0.5, 0.1, 0.98
BASE_SEED = 10000
X_MAX = 6


def config(rule=None) -> GameConfig:
    return GameConfig(N, rule or R.pc(), Geometric(V, DECAY), Independent(P), DELTA)


def rule_of(name: str):
    return {"PC": R.pc(), "PP": R.pp()}[name]


def out_dir(task: str) -> Path:
    d = OUT / task
    (d / "figures").mkdir(parents=True, exist_ok=True)
    return d


def save_json(obj, path: Path) -> None:
    def default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        if isinstance(o, (np.bool_,)):
            return bool(o)
        raise TypeError(type(o))

    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=default), encoding="utf-8")


# ----- loading ----------------------------------------------------------------------


@lru_cache(maxsize=1)
def load_batch():
    """Returns (episodes, calls).

    episodes: dict[(cell, ep)] -> list[RoundRecord]
    calls: DataFrame, one row per agent decision (tau >= 1 rounds only).
    """
    episodes, rows = {}, []
    for cell in CELLS:
        for path in sorted((RAW / cell / "en_v1").glob("ep*.jsonl")):
            start, records, calls = load_episode(path)
            ep = start["episode"]
            episodes[(cell, ep)] = records
            for c in calls:
                rows.append(
                    {
                        "cell": cell,
                        "rule": cell.split("-")[0],
                        "info": cell.split("-")[1],
                        "episode": ep,
                        "period": c["period"],
                        "tau": c["tau"],
                        "member": c["member"],
                        "issues": tuple(c["issues"]),
                        "action": c["action"],
                        "action_valid": c["action_valid"],
                        "parse_ok": c["parse_ok"],
                        "rationale": c.get("rationale") or "",
                        "call_id": c["call_id"],
                        "input_tokens": c.get("input_tokens", 0),
                        "output_tokens": c.get("output_tokens", 0),
                        "reasoning_tokens": c.get("reasoning_tokens", 0),
                        "latency_s": c.get("latency_s", np.nan),
                        "model": c.get("model"),
                    }
                )
    calls = pd.DataFrame(rows)
    return episodes, calls


def episode_lengths() -> dict[int, int]:
    return {e: draw_episode(BASE_SEED, e, N, DELTA).length for e in range(30)}


def draws():
    return [draw_episode(BASE_SEED, e, N, DELTA) for e in range(30)]


# ----- references (background benchmarks) -------------------------------------------


@lru_cache(maxsize=None)
def fb_ref():
    return first_best_reference(config(), X_MAX)


@lru_cache(maxsize=None)
def eq_ref(rule: str, info: str):
    return equilibrium_reference(replace(config(), rule=rule_of(rule)), X_MAX, info=info)


def decisions(add_refs: bool = True) -> pd.DataFrame:
    """Agent-decision table with state features and background gains."""
    _, calls = load_batch()
    d = calls.copy()
    iss = np.array(d["issues"].tolist())
    m = d["member"].to_numpy()
    d["own"] = iss[np.arange(len(d)), m]
    d["others_total"] = iss.sum(1) - d["own"]
    d["others_with_issue"] = (iss > 0).sum(1) - (d["own"] > 0)
    d["team_total"] = iss.sum(1)
    d["vote_c"] = (d["action"] == "COORDINATE").astype(int)
    d["pc"] = (d["rule"] == "PC").astype(int)
    d["public"] = (d["info"] == "public").astype(int)
    if add_refs:
        fb = fb_ref()
        uniq = {k: None for k in zip(d["issues"], d["tau"])}
        cache_fb = {}
        for x, t in uniq:
            g = fb.gains(np.array(x), t)
            cache_fb[(x, t)] = (g.dpi, g.dw, fb.prescribes_coordination(np.array(x), t))
        d["dpi_FB"] = [cache_fb[(x, t)][0][i] for x, t, i in zip(d["issues"], d["tau"], m)]
        d["dW_FB"] = [cache_fb[(x, t)][1] for x, t in zip(d["issues"], d["tau"])]
        d["need"] = [cache_fb[(x, t)][2] for x, t in zip(d["issues"], d["tau"])]
        # rule-own equilibrium continuation (public-information version; the
        # private one is identical at the chosen parameters, benchmarks.md §3)
        dpi_eq, dw_eq = np.empty(len(d)), np.empty(len(d))
        for rule in ("PC", "PP"):
            ref = eq_ref(rule, "public")
            sel = (d["rule"] == rule).to_numpy()
            cache = {}
            for idx in np.flatnonzero(sel):
                key = (d["issues"].iat[idx], d["tau"].iat[idx])
                if key not in cache:
                    cache[key] = ref.gains(np.array(key[0]), key[1])
                g = cache[key]
                dpi_eq[idx] = g.dpi[m[idx]]
                dw_eq[idx] = g.dw
        d["dpi_EQ"] = dpi_eq
        d["dW_EQ"] = dw_eq
    return d


def rounds_table() -> pd.DataFrame:
    """Team-period table for every logged round (tau = 0 included)."""
    episodes, _ = load_batch()
    fb = fb_ref()
    rows = []
    for (cell, ep), recs in episodes.items():
        for r in recs:
            g = fb.gains(r.issues, r.tau)
            rows.append(
                {
                    "cell": cell,
                    "rule": cell.split("-")[0],
                    "info": cell.split("-")[1],
                    "episode": ep,
                    "period": r.period,
                    "tau": r.tau,
                    "eligible": r.tau >= 1,
                    "issues": tuple(int(v) for v in r.issues),
                    "total_issues": int(r.issues.sum()),
                    "members_with_issue": int((r.issues > 0).sum()),
                    "n_votes_c": int(r.votes.sum()),
                    "n_members": len(r.votes),
                    "outcome_c": bool(r.outcome),
                    "welfare": float(r.welfare),
                    "arrivals": int(r.arrivals.sum()),
                    "need": r.tau >= 1 and fb.prescribes_coordination(r.issues, r.tau),
                    "dW_fb": g.dw,
                    "truncated": g.truncated,
                }
            )
    return pd.DataFrame(rows)
