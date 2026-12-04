"""Phase 1.2 calibration: pick environment parameters for the main LLM experiment.

For each candidate (issue probability p, productivity decay) with n = 4,
v = 1 and delta = 0.98, compute the first best, rational equilibria under PC and
PP with public and private information, and the best fixed interval. Criteria
(docs/PLAN.md §1):
  * first best coordinates at a moderate rate (not almost never / always);
  * PC and PP differ clearly in team welfare;
  * individual and team gains from coordinating are not collinear across the
    states the team actually visits, so alpha can be identified in Phase 2.

Usage:  uv run python scripts/calibrate_env.py [--quick]
Writes: results/tables/calibration_phase1.csv
"""

from __future__ import annotations

import argparse
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from meeting_game import GameConfig, Geometric, Independent, fi, pc, pp
from meeting_game.dp import (
    best_cycle,
    first_best,
    occupancy,
    outcome_values,
    solve_equilibrium,
)

N, V, DELTA = 4, 1.0, 0.98
OUT = Path(__file__).resolve().parents[1] / "results" / "tables" / "calibration_phase1.csv"


def coord_share(space, outcome) -> float:
    return float(occupancy(space, outcome)[outcome].sum())


def gain_stats(eq) -> dict:
    """Occupancy-weighted spread of member 0's individual gain from C vs P, and
    its correlation with the team gain, over states where tau >= 1."""
    sp = eq.space
    q_p, q_c = outcome_values(sp, eq.values)
    gain_i = (q_c - q_p)[0]
    gain_team = (q_c - q_p).sum(axis=0)
    w = occupancy(sp, eq.outcome).copy()
    w[:, 0] = 0.0  # coordination impossible at tau = 0
    w /= w.sum()
    mean_i = (w * gain_i).sum()
    mean_t = (w * gain_team).sum()
    sd_i = np.sqrt((w * (gain_i - mean_i) ** 2).sum())
    sd_t = np.sqrt((w * (gain_team - mean_t) ** 2).sum())
    cov = (w * (gain_i - mean_i) * (gain_team - mean_t)).sum()
    return {"gain_sd": sd_i, "gain_corr": cov / (sd_i * sd_t) if sd_i * sd_t > 0 else np.nan}


def evaluate_cell(p: float, decay: float, x_max: int, tau_cap: int) -> dict:
    base = GameConfig(N, pc(), Geometric(V, decay), Independent(p), DELTA)
    fb = first_best(base, x_max)
    fb_out = np.column_stack([np.zeros(fb.space.n_x, dtype=bool), fb.coordinate])
    row = {
        "p": p,
        "decay": decay,
        "x_max": x_max,
        "fb_value_per_period": fb.v0 * (1 - DELTA),
        "fb_coord_share": coord_share(fb.space, fb_out),
    }
    for name, rule in (("PC", pc()), ("PP", pp())):
        for info in ("public", "private"):
            eq = solve_equilibrium(replace(base, rule=rule), x_max, info=info, tau_cap=None if info == "public" else tau_cap)
            key = f"{name}_{info}"
            row[f"{key}_eff"] = eq.team_v0 / fb.v0
            row[f"{key}_coord_share"] = coord_share(eq.space, eq.outcome)
            row[f"{key}_converged"] = eq.converged
            if info == "public":
                for k, v in gain_stats(eq).items():
                    row[f"{key}_{k}"] = v
    t_star, v_fi = best_cycle(fi, base, x_max, cycles=range(2, 41))
    row["FI_T_star"] = t_star
    row["FI_eff"] = v_fi / fb.v0
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="small grid for a smoke run")
    args = ap.parse_args()
    ps = [0.1] if args.quick else [0.05, 0.1, 0.15, 0.2]
    decays = [0.5] if args.quick else [0.3, 0.5, 0.7]
    rows = []
    for p in ps:
        for decay in decays:
            t0 = time.time()
            rows.append(evaluate_cell(p, decay, x_max=6, tau_cap=30))
            print(f"p={p} decay={decay} done in {time.time() - t0:.1f}s", flush=True)
    # truncation check for the default cell
    rows.append(evaluate_cell(0.1, 0.5, x_max=8, tau_cap=30))
    df = pd.DataFrame(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False, float_format="%.4f")
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(df.round(3).to_string(index=False))
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
