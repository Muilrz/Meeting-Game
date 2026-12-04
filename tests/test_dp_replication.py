"""Replication of Roels & Corbett (2024): Tables 3, 4, 6 and Propositions 1, 3, 6.

Paper values are rounded to whole percentages, so cells must match within 0.6
percentage points.
"""

import numpy as np
import pytest

from meeting_game import (
    Binary,
    GameConfig,
    Independent,
    Joint,
    PerfectlyCorrelated,
    Tabular,
    fi,
    hs,
    hs_cmax,
    hs_cmin,
    pc,
    pc_cmin,
    pp,
    pp_cmax,
)
from meeting_game.dp import best_cycle, first_best, solve_equilibrium

TOL = 0.6  # percentage points
RATIOS = [1 / 9, 1 / 3, 1, 3, 9]  # v1 / v2 (columns)
P2S = [0, 0.25, 0.5, 0.75, 1]  # rows

# R&C Table 3 (p1 = 0.3, delta = 0.7): V^pi / V^FB in %.
TABLE3 = {
    "PC": [[86, 92, 100, 100, 100], [90, 94, 100, 95, 93], [94, 96, 99, 91, 86],
           [97, 98, 97, 86, 80], [100, 100, 94, 81, 75]],
    "PP": [[100, 100, 96, 84, 76], [92, 95, 99, 93, 89], [86, 91, 100, 97, 95],
           [81, 89, 100, 99, 98], [79, 89, 100, 100, 100]],
    "HS1": [[86, 92, 100, 100, 100], [82, 89, 99, 100, 100], [80, 87, 100, 100, 100],
            [79, 88, 100, 100, 100], [79, 89, 100, 100, 100]],
}  # fmt: skip

# R&C Table 4 (same parameters, cycle length optimized over 2..50).
TABLE4 = {
    "PC-Cmin": [[100, 100, 100, 100, 100], [90, 94, 100, 95, 93], [94, 96, 99, 91, 87],
                [97, 98, 97, 88, 85], [100, 100, 94, 86, 84]],
    "PP-Cmax": [[100, 100, 96, 88, 85], [92, 95, 99, 93, 89], [88, 92, 100, 97, 95],
                [90, 93, 100, 99, 98], [100, 100, 100, 100, 100]],
    "HS1-Cmin": [[100, 100, 100, 100, 100], [84, 89, 99, 100, 100], [81, 87, 100, 100, 100],
                 [79, 88, 100, 100, 100], [79, 89, 100, 100, 100]],
    "HS1-Cmax": [[86, 92, 100, 100, 100], [83, 89, 99, 100, 100], [85, 89, 100, 100, 100],
                 [90, 92, 100, 100, 100], [100, 100, 100, 100, 100]],
}  # fmt: skip

BASIC = {"PC": pc(), "PP": pp(), "HS1": hs(0)}
ENHANCED = {
    "PC-Cmin": pc_cmin,
    "PP-Cmax": pp_cmax,
    "HS1-Cmin": lambda t: hs_cmin(t, 0),
    "HS1-Cmax": lambda t: hs_cmax(t, 0),
}


def two_worker(rule, ratio, p2, p1=0.3, delta=0.7):
    return GameConfig(
        n=2,
        rule=rule,
        productivity=Binary(v=[ratio, 1.0]),
        arrivals=Independent([p1, p2]),
        delta=delta,
    )


@pytest.mark.parametrize("name", TABLE3)
def test_table3_basic_rules(name):
    for r, p2 in enumerate(P2S):
        for c, ratio in enumerate(RATIOS):
            cfg = two_worker(BASIC[name], ratio, p2)
            eq = solve_equilibrium(cfg, x_max=1)
            assert eq.converged
            pct = 100 * eq.team_v0 / first_best(cfg, x_max=1).v0
            assert abs(pct - TABLE3[name][r][c]) <= TOL, (name, p2, ratio, pct)


@pytest.mark.parametrize("name", TABLE4)
def test_table4_rules_with_cycle_limits(name):
    for r, p2 in enumerate(P2S):
        for c, ratio in enumerate(RATIOS):
            cfg = two_worker(pc(), ratio, p2)
            _, v = best_cycle(ENHANCED[name], cfg, x_max=1, cycles=range(2, 51))
            pct = 100 * v / first_best(cfg, x_max=1).v0
            assert abs(pct - TABLE4[name][r][c]) <= TOL, (name, p2, ratio, pct)


def table6_productivity(theta, lam, v=1.0):
    """R&C Table 6: f(x) = lam*v + (1-lam)*2v(theta+1-x)/(theta+2) for x <= theta, else 0."""
    vals = [lam * v + (1 - lam) * 2 * v * (theta + 1 - x) / (theta + 2) for x in range(theta + 1)]
    return Tabular(vals + [0.0])


# (delta, P[1,0], P[0,1], P[1,1], theta, lambda, V^FI(T*)/V^FB in %)
TABLE6 = [
    (0.99, 0, 0, 0.1, 0, 1, 76), (0.99, 0, 0, 0.1, 1, 1, 89), (0.99, 0, 0, 0.1, 2, 1, 93),
    (0.99, 0, 0, 0.1, 3, 1, 95), (0.99, 0, 0, 0.1, 4, 1, 97), (0.99, 0, 0, 0.1, 1, 0, 83),
    (0.99, 0, 0, 0.1, 2, 0, 87), (0.99, 0, 0, 0.1, 3, 0, 90), (0.99, 0, 0, 0.1, 4, 0, 92),
    (0.99, 0, 0, 0.2, 0, 1, 74), (0.99, 0, 0, 0.3, 0, 1, 74), (0.99, 0, 0, 0.4, 0, 1, 75),
    (0.99, 0, 0, 0.5, 0, 1, 75), (0.99, 0.1, 0.1, 0.1, 0, 1, 80), (0.99, 0.1, 0.1, 0.2, 0, 1, 80),
    (0.99, 0.2, 0.2, 0.1, 0, 1, 85), (0.99, 0.2, 0.2, 0.2, 0, 1, 86), (0.99, 0.1, 0, 0.1, 0, 1, 78),
    (0.99, 0.2, 0, 0.1, 0, 1, 80), (0.99, 0.3, 0, 0.1, 0, 1, 82), (0.99, 0.4, 0, 0.1, 0, 1, 85),
    (0.9, 0, 0, 0.1, 0, 1, 80), (0.8, 0, 0, 0.1, 0, 1, 84), (0.7, 0, 0, 0.1, 0, 1, 89),
]  # fmt: skip


@pytest.mark.parametrize("row", TABLE6)
def test_table6_fixed_interval(row):
    delta, p10, p01, p11, theta, lam, paper = row
    arrivals = Joint(((1, 0), (0, 1), (1, 1), (0, 0)), (p10, p01, p11, 1 - p10 - p01 - p11))
    cfg = GameConfig(2, pc(), table6_productivity(theta, lam), arrivals, delta)
    _, v = best_cycle(fi, cfg, x_max=theta + 1, cycles=range(2, 301))
    pct = 100 * v / first_best(cfg, x_max=theta + 1).v0
    assert abs(pct - paper) <= TOL, (row, pct)


def test_table6_baseline_with_perfectly_correlated_process():
    cfg = GameConfig(2, pc(), Binary(1.0), PerfectlyCorrelated(0.1), 0.99)
    t_star, v = best_cycle(fi, cfg, x_max=1, cycles=range(2, 101))
    assert abs(100 * v / first_best(cfg, x_max=1).v0 - 76) <= TOL


# ----- propositions -------------------------------------------------------------------


@pytest.mark.parametrize(
    "cfg",
    [
        two_worker(pc(), 3, 0.5),
        GameConfig(3, pc(), Tabular([1.0, 0.6, 0.3, 0.0]), Independent([0.1, 0.2, 0.3]), 0.9),
        GameConfig(4, pc(), Tabular([1.0, 0.5, 0.25, 0.125, 0.0]), Independent(0.1), 0.98),
    ],
)
def test_proposition1_first_best_is_a_threshold_policy(cfg):
    """A^FB(x) = P iff sum_i f_i(x_i) > phi, with V^FB = phi / (delta (1 - delta))."""
    fb = first_best(cfg, x_max=4)
    phi = cfg.delta * (1 - cfg.delta) * fb.v0
    team_out = fb.space.output.sum(axis=1)
    produce = ~fb.coordinate
    assert np.all(team_out[produce] > phi - 1e-9)
    assert np.all(team_out[fb.coordinate] <= phi + 1e-9)


def test_proposition3_bounds_for_two_workers():
    """V^PC/V^FB >= 1/(1+delta), V^PP/V^FB >= 1-delta^2 (Assumption 1, n = 2)."""
    for delta in (0.5, 0.7, 0.9, 0.95):
        for p1 in (0.05, 0.3, 0.7, 1.0):
            for p2 in (0.0, 0.25, 0.6, 1.0):
                for ratio in (0.1, 1.0, 10.0):
                    fb = first_best(two_worker(pc(), ratio, p2, p1, delta), x_max=1).v0
                    v_pc = solve_equilibrium(two_worker(pc(), ratio, p2, p1, delta), 1).team_v0
                    v_pp = solve_equilibrium(two_worker(pp(), ratio, p2, p1, delta), 1).team_v0
                    assert v_pc / fb >= 1 / (1 + delta) - 1e-9
                    assert v_pp / fb >= 1 - delta**2 - 1e-9


def test_proposition6_fixed_interval_bound_and_tightness():
    """V^FI(T*)/V^FB >= (16 + sqrt(13))/27, tight for one worker with binary
    productivity, P[1] = (5 - sqrt(13))/6 and delta -> 1."""
    bound = (16 + np.sqrt(13)) / 27
    for p in (0.05, 0.2, 0.5):
        for delta in (0.8, 0.95, 0.99):
            cfg = GameConfig(1, pc(), Binary(1.0), Independent(p), delta)
            _, v = best_cycle(fi, cfg, x_max=1, cycles=range(2, 200))
            assert v / first_best(cfg, x_max=1).v0 >= bound - 1e-9
    p_tight = (5 - np.sqrt(13)) / 6
    cfg = GameConfig(1, pc(), Binary(1.0), Independent(p_tight), 0.999)
    _, v = best_cycle(fi, cfg, x_max=1, cycles=range(2, 30))
    assert v / first_best(cfg, x_max=1).v0 - bound < 0.005
