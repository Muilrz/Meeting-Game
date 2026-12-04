"""Counterfactual values (dpi, dW) and outcome metrics."""

import numpy as np
import pytest

from meeting_game import (
    GameConfig,
    Geometric,
    Independent,
    RoundRecord,
    draw_episode,
    pc,
    play_episode,
    pp,
)
from meeting_game.counterfactual import equilibrium_reference, first_best_reference
from meeting_game.dp import first_best, occupancy, solve_equilibrium
from meeting_game.metrics import (
    agent_round_table,
    paired_welfare,
    round_table,
    summarize,
    summarize_by_episode,
)

MAIN = dict(n=4, productivity=Geometric(1.0, 0.5), arrivals=Independent(0.1), delta=0.98)


def cfg(rule):
    return GameConfig(rule=rule, **MAIN)


@pytest.fixture(scope="module")
def fb_ref():
    return first_best_reference(cfg(pc()))


@pytest.fixture(scope="module")
def eq_pc():
    return equilibrium_reference(cfg(pc()))


@pytest.fixture(scope="module")
def eq_pp():
    return equilibrium_reference(cfg(pp()))


def run(config, reference, episodes=300, base_seed=100):
    policy = reference.policy()
    return {
        e: play_episode(config, draw_episode(base_seed, e, config.n, config.delta), policy)
        for e in range(episodes)
    }


# ----- counterfactual values --------------------------------------------------------


def test_fb_need_is_positive_team_gain(fb_ref):
    sp = fb_ref.space
    for xi in range(sp.n_x):
        x = sp.xs[xi]
        g = fb_ref.gains(x, 1)
        assert fb_ref.prescribes_coordination(x, 1) == (g.dw >= -1e-10)
        assert np.isclose(g.dw, g.dpi.sum())


def test_fb_values_match_first_best_value(fb_ref):
    v0 = first_best(cfg(pc()), 6).v0
    # at x = 0 the FB produces, so its value is the produce Q-value
    assert np.isclose(fb_ref.q_produce[:, 0, 1].sum(), v0)


def test_equilibrium_votes_follow_individual_gains(eq_pc, eq_pp):
    for ref in (eq_pc, eq_pp):
        dpi = ref.q_coordinate - ref.q_produce
        np.testing.assert_array_equal(ref.votes[:, :, 1], dpi[:, :, 1] >= -1e-10)


def test_individual_and_team_gains_diverge_somewhere(fb_ref):
    """Some states make coordinating good for the member with an issue but bad
    for the team: the tension alpha is identified from (D-011)."""
    sp = fb_ref.space
    opposite = 0
    for xi in range(sp.n_x):
        g = fb_ref.gains(sp.xs[xi], 1)
        opposite += int(((g.dpi > 1e-9) & (g.dw < -1e-9)).any())
    assert opposite > 0


def test_truncation_is_flagged(fb_ref):
    assert fb_ref.gains([7, 0, 0, 0], 3).truncated
    assert not fb_ref.gains([6, 0, 0, 0], 3).truncated


# ----- metrics on benchmark policies ------------------------------------------------


def test_first_best_play_has_no_false_or_missed_coordination(fb_ref):
    rounds = round_table(run(cfg(pc()), fb_ref), fb_ref)
    m = summarize(rounds)
    assert m["false_coord_rate"] == 0
    assert m["missed_coord_rate"] == 0
    assert m["repair_precision"] == 1


def test_rational_pc_overcoordinates_and_pp_undercoordinates(fb_ref, eq_pc, eq_pp):
    m_pc = summarize(round_table(run(cfg(pc()), eq_pc), fb_ref))
    m_pp = summarize(round_table(run(cfg(pp()), eq_pp), fb_ref))
    assert m_pc["false_coord_rate"] > 0.2 and m_pc["missed_coord_rate"] == 0
    assert m_pp["missed_coord_rate"] > 0.5 and m_pp["false_coord_rate"] == 0
    # under PC every C vote is converted; under PP most are not
    assert m_pc["vote_conversion"] == 1
    assert m_pp["vote_conversion"] < 0.5


def test_simulated_coordination_share_matches_dp(fb_ref):
    for rule in (pc(), pp()):
        eq = solve_equilibrium(cfg(rule), 6)
        analytic = float(occupancy(eq.space, eq.outcome)[eq.outcome].sum())
        ref = equilibrium_reference(cfg(rule))
        m = summarize(round_table(run(cfg(rule), ref, episodes=1500), fb_ref))
        assert abs(m["team_coord_rate"] - analytic) < 0.02, rule.name


def test_paired_welfare_first_best_beats_equilibrium(fb_ref, eq_pc):
    draws = [draw_episode(200, e, 4, 0.98) for e in range(1500)]
    w_fb = paired_welfare(cfg(pc()), draws, fb_ref)
    w_pc = paired_welfare(cfg(pc()), draws, eq_pc)
    assert w_fb.mean() > w_pc.mean()
    se = w_fb.std() / np.sqrt(len(w_fb))
    assert abs(w_fb.mean() - first_best(cfg(pc()), 6).v0) < 4 * se


# ----- metric formulas on a hand-made log -------------------------------------------


def rec(period, tau, issues, votes, outcome, payoffs, arrivals):
    return RoundRecord(
        period=period,
        tau=tau,
        issues=np.array(issues),
        votes=np.array(votes, dtype=bool),
        outcome=outcome,
        payoffs=np.array(payoffs, dtype=float),
        arrivals=np.array(arrivals),
    )


def test_metric_formulas_by_hand(fb_ref):
    # 4 members; FB needs a meeting when two members have issues, not when one does
    assert not fb_ref.prescribes_coordination([1, 0, 0, 0], 2)
    assert fb_ref.prescribes_coordination([1, 1, 1, 1], 2)
    log = {
        "e1": [
            rec(1, 0, [0, 0, 0, 0], [0, 0, 0, 0], False, [1, 1, 1, 1], [1, 0, 0, 0]),
            rec(2, 1, [1, 0, 0, 0], [1, 0, 0, 0], True, [0, 0, 0, 0], [0, 0, 0, 0]),  # false
            rec(3, 0, [0, 0, 0, 0], [0, 0, 0, 0], False, [1, 1, 1, 1], [1, 1, 1, 1]),
            rec(4, 1, [1, 1, 1, 1], [1, 1, 0, 0], False, [.5] * 4, [0, 0, 0, 0]),  # missed
            rec(5, 2, [1, 1, 1, 1], [1, 1, 1, 1], True, [0, 0, 0, 0], [0, 0, 0, 0]),  # needed
        ]
    }
    m = summarize(round_table(log, fb_ref))
    assert m["periods"] == 5
    assert m["team_coord_rate"] == pytest.approx(2 / 5)
    # eligible rounds: periods 2, 4, 5 -> 12 agent-rounds, 1 + 2 + 4 C votes
    assert m["individual_coord_rate"] == pytest.approx(7 / 12)
    assert m["vote_conversion"] == pytest.approx(5 / 7)
    assert m["initiation_success"] == pytest.approx(2 / 3)
    assert m["false_coord_rate"] == pytest.approx(1 / 2)
    assert m["missed_coord_rate"] == pytest.approx(1 / 2)
    assert m["false_coord_loss"] == pytest.approx(-fb_ref.gains([1, 0, 0, 0], 1).dw)
    assert m["missed_coord_loss"] == pytest.approx(fb_ref.gains([1, 1, 1, 1], 1).dw)
    assert m["false_coord_loss"] > 0 and m["missed_coord_loss"] > 0
    assert m["repair_precision"] == 1
    # issues arrived: 1 + 4 = 5; cleared: 1 (period 2) + 4 (period 5) = 5
    assert m["repair_coverage"] == pytest.approx(1.0)
    assert m["welfare_per_period"] == pytest.approx((4 + 4 + 2) / 5)
    by_ep = summarize_by_episode(round_table(log, fb_ref))
    assert len(by_ep) == 1 and by_ep.iloc[0].false_coord_rate == pytest.approx(0.5)


def test_agent_round_table_columns(fb_ref, eq_pc):
    log = run(cfg(pc()), eq_pc, episodes=3)
    df = agent_round_table(log, [fb_ref, eq_pc])
    assert len(df) == 4 * sum(len(v) for v in log.values())
    for name in ("FB", "EQ-PC-public"):
        team = df.groupby(["episode", "period"])[f"dpi_{name}"].sum()
        dw = df.groupby(["episode", "period"])[f"dW_{name}"].first()
        np.testing.assert_allclose(team.values, dw.values, atol=1e-9)
