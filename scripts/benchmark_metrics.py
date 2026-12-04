"""Phase 1.3: outcome metrics of the benchmark policies at the main parameters.

Plays the first best and the rational equilibria (PC / PP, public / private) on
the same pre-drawn episodes and reports the metrics of docs/phase1/metrics.md.
These are the reference lines for the LLM results in 1.7.

Usage:  uv run python scripts/benchmark_metrics.py [--episodes 2000]
Writes: results/tables/benchmark_metrics_phase1.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from meeting_game import GameConfig, Geometric, Independent, draw_episode, pc, play_episode, pp
from meeting_game.counterfactual import equilibrium_reference, first_best_reference
from meeting_game.metrics import round_table, summarize

OUT = Path(__file__).resolve().parents[1] / "results" / "tables" / "benchmark_metrics_phase1.csv"
BASE_SEED = 31_000  # benchmark-only namespace, disjoint from pilot and formal runs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=2000)
    args = ap.parse_args()

    def cfg(rule):
        return GameConfig(4, rule, Geometric(1.0, 0.5), Independent(0.1), 0.98)

    fb = first_best_reference(cfg(pc()))
    draws = [draw_episode(BASE_SEED, e, 4, 0.98) for e in range(args.episodes)]
    policies = [("FB", cfg(pc()), fb)]
    for rule in (pc(), pp()):
        for info in ("public", "private"):
            ref = equilibrium_reference(cfg(rule), info=info, tau_cap=None if info == "public" else 30)
            policies.append((ref.name, cfg(rule), ref))

    rows = []
    fb_total = None
    for name, config, ref in policies:
        policy = ref.policy()
        log = {e: play_episode(config, d, policy) for e, d in enumerate(draws)}
        m = summarize(round_table(log, fb))
        total = m["welfare_per_episode"] * m["episodes"]
        if name == "FB":
            fb_total = total
        m["paired_efficiency"] = total / fb_total
        rows.append({"policy": name, **m})
        print(f"{name} done", flush=True)

    df = pd.DataFrame(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False, float_format="%.4f")
    cols = [
        "policy", "team_coord_rate", "individual_coord_rate", "vote_conversion",
        "false_coord_rate", "missed_coord_rate", "repair_precision", "repair_coverage",
        "mean_backlog", "welfare_per_period", "paired_efficiency",
    ]  # fmt: skip
    with pd.option_context("display.width", 250):
        print(df[cols].round(3).to_string(index=False))
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
