"""Internal consistency of the DP benchmarks."""

import itertools

import numpy as np
import pytest

from meeting_game import (
    Binary,
    GameConfig,
    Geometric,
    Independent,
    Joint,
    Tabular,
    draw_episode,
    fi,
    hs,
    ksv,
    pc,
    pc_cmin,
    play_episode,
    pp,
    pp_cmax,
)
from meeting_game.dp import (
    build_space,
    evaluate,
    first_best,
    occupancy,
    outcome_values,
    rule_outcome,
    solve_equilibrium,
)


def test_vectorized_rule_matches_scalar_rule():
    rng = np.random.default_rng(0)
    for rule in (pc(), pp(), hs(1), ksv(2), fi(4), pc_cmin(3), pp_cmax(3)):
        votes = rng.random((200, 3)) < 0.5
        taus = rng.integers(0, 7, size=200)
        fast = rule.coordinate_many(votes, taus)
        slow = [rule.coordinate(v, t) for v, t in zip(votes, taus)]
        np.testing.assert_array_equal(fast, slow)


def test_tabular_and_joint():
    f = Tabular([1.0, 0.4, 0.0])
    np.testing.assert_allclose(f(np.array([0, 1, 2, 5])), [1, 0.4, 0, 0])
    with pytest.raises(ValueError):
        Tabular([1.0, 2.0])
    j = Joint(((1, 0), (0, 1), (0, 0)), (0.2, 0.3, 0.5))
    np.testing.assert_allclose(j.marginal(2), [0.2, 0.3])
    np.testing.assert_array_equal(j.from_uniforms(np.array([0, 0, 0.1]), 2), [1, 0])
    np.testing.assert_array_equal(j.from_uniforms(np.array([0, 0, 0.3]), 2), [0, 1])
    np.testing.assert_array_equal(j.from_uniforms(np.array([0, 0, 0.9]), 2), [0, 0])
    with pytest.raises(ValueError):
        Joint(((1, 0),), (0.5,))


def test_independent_patterns_sum_to_one():
    xi, prob = Independent([0.1, 0.5, 0.9]).patterns(3)
    assert abs(prob.sum() - 1) < 1e-12
    np.testing.assert_allclose(prob @ xi, [0.1, 0.5, 0.9])


@pytest.mark.parametrize("info", ["public", "private"])
@pytest.mark.parametrize("rule", [pc(), pp(), hs(0), ksv(2)])
def test_binary_equilibrium_is_vote_c_iff_own_issue(rule, info):
    """R&C Lemmas EC.1/EC.2: with binary productivity every member votes C iff
    they have an issue, under any rule and either information structure."""
    cfg = GameConfig(3, rule, Binary(1.0), Independent([0.1, 0.2, 0.3]), 0.9)
    eq = solve_equilibrium(cfg, x_max=1, info=info, tau_cap=None if info == "public" else 12)
    assert eq.converged
    expected = eq.space.xs.T > 0
    tau_pos = eq.space.taus >= 1
    occ = occupancy(eq.space, eq.outcome)
    for i in range(3):
        for t in np.flatnonzero(tau_pos):
            reached = occ[:, t] > 0 if info == "private" else slice(None)
            np.testing.assert_array_equal(eq.votes[i, reached, t], expected[i, reached])


def test_first_best_beats_every_rule():
    cfg = GameConfig(3, pc(), Geometric(1.0, 0.5), Independent(0.15), 0.95)
    fb = first_best(cfg, x_max=5).v0
    for rule in (pc(), pp(), hs(0), ksv(2)):
        for info in ("public", "private"):
            eq = solve_equilibrium(
                GameConfig(3, rule, cfg.productivity, cfg.arrivals, cfg.delta), 5, info=info
            )
            assert eq.team_v0 <= fb + 1e-9


def test_outcome_values_are_consistent_with_values():
    """V_i = q_c where the team coordinates and q_p where it produces."""
    cfg = GameConfig(2, pp_cmax(4), Geometric(1.0, 0.6), Independent([0.2, 0.3]), 0.9)
    space = build_space(cfg, x_max=4)
    votes = np.broadcast_to((space.xs.T > 1)[:, :, None], (2, space.n_x, space.n_tau))
    out = rule_outcome(space, votes)
    v = evaluate(space, out)
    q_p, q_c = outcome_values(space, v)
    np.testing.assert_allclose(v, np.where(out[None], q_c, q_p), atol=1e-10)


def test_occupancy_is_a_distribution_matching_simulation():
    cfg = GameConfig(2, pc(), Binary(1.0), Independent([0.2, 0.3]), 0.9)
    eq = solve_equilibrium(cfg, x_max=1)
    occ = occupancy(eq.space, eq.outcome)
    assert abs(occ.sum() - 1) < 1e-10
    # expected share of coordination periods in an episode
    analytic = float(occ[eq.outcome].sum())
    meets = periods = 0
    for e in range(3000):
        hist = play_episode(cfg, draw_episode(2, e, 2, cfg.delta), lambda s: s.issues > 0)
        meets += sum(r.outcome for r in hist)
        periods += len(hist)
    assert abs(meets / periods - analytic) < 0.015


def test_dp_value_matches_random_termination_simulation():
    """E[total undiscounted output of an episode] equals sum_i V_i(0, 0)."""
    cfg = GameConfig(3, pc(), Geometric(1.0, 0.5), Independent(0.15), 0.9)
    eq = solve_equilibrium(cfg, x_max=6)
    sp = eq.space

    def policy(state):
        x = sp.x_index(state.issues)
        return eq.votes[:, x, min(state.tau, sp.tau_cap)]

    totals = [
        sum(r.welfare for r in play_episode(cfg, draw_episode(4, e, 3, cfg.delta), policy))
        for e in range(4000)
    ]
    se = np.std(totals) / np.sqrt(len(totals))
    assert abs(np.mean(totals) - eq.team_v0) < 4 * se


def test_free_riding_cycle_resolved_by_asynchronous_updates():
    """With slow productivity decay, simultaneous best responses cycle: if everyone
    calls a meeting at the first issue, each member prefers to tolerate one and
    let the others call it, and vice versa. Asynchronous updates find a pure
    equilibrium in which members differ in their tolerance."""
    cfg = GameConfig(4, pc(), Geometric(1.0, 0.7), Independent(0.15), 0.98)
    eq = solve_equilibrium(cfg, x_max=6)
    assert eq.converged
    tolerance = {int(eq.space.xs[eq.votes[i, :, 1], i].min()) for i in range(4)}
    assert tolerance == {1, 2}


def test_main_cell_equilibrium_is_vote_c_at_first_issue():
    """At the main-experiment parameters (DECISIONS D-011) the rational
    equilibrium under PC and PP is: vote C iff you have at least one issue."""
    for rule in (pc(), pp()):
        cfg = GameConfig(4, rule, Geometric(1.0, 0.5), Independent(0.1), 0.98)
        eq = solve_equilibrium(cfg, x_max=6)
        assert eq.converged and eq.iterations == 1
        expected = eq.space.xs.T > 0
        np.testing.assert_array_equal(eq.votes[:, :, 1], expected)


def test_private_information_is_no_better_than_first_best_and_converges():
    cfg = GameConfig(4, pc(), Geometric(1.0, 0.5), Independent(0.1), 0.95)
    eq = solve_equilibrium(cfg, x_max=4, info="private", tau_cap=20)
    assert eq.converged
    assert eq.team_v0 <= first_best(cfg, x_max=4).v0 + 1e-9
    # private votes depend only on (own issues, tau)
    for i in range(4):
        for xi_val, t in itertools.product(range(5), range(21)):
            rows = eq.space.xs[:, i] == xi_val
            assert len(set(eq.votes[i, rows, t].tolist())) == 1
