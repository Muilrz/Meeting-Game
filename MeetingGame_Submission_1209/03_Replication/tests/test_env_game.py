"""Productivity, arrivals, episode draws and the game engine."""

import numpy as np
import pytest

from meeting_game import (
    Binary,
    GameConfig,
    Geometric,
    Independent,
    Linear,
    MeetingGame,
    PerfectlyCorrelated,
    Threshold,
    draw_episode,
    fi,
    pc,
    play_episode,
    pp,
)

X = np.array([0, 1, 2, 3])


# ----- productivity -----------------------------------------------------------------


def test_productivity_values():
    np.testing.assert_allclose(Binary(v=2.0)(X), [2, 0, 0, 0])
    np.testing.assert_allclose(Binary(v=2.0, base=0.5)(X), [2, 0.5, 0.5, 0.5])
    np.testing.assert_allclose(Threshold(v=1.0, tolerance=1)(X), [1, 1, 0, 0])
    np.testing.assert_allclose(Linear(v=1.0, zero_at=2)(X), [1, 0.5, 0, 0])
    np.testing.assert_allclose(Geometric(v=1.0, decay=0.5)(X), [1, 0.5, 0.25, 0.125])


def test_productivity_heterogeneous_and_nonincreasing():
    f = Geometric(v=[1.0, 2.0], decay=[0.5, 0.9])
    np.testing.assert_allclose(f(np.array([1, 1])), [0.5, 1.8])
    for g in (Binary(), Threshold(tolerance=2), Linear(zero_at=4), Geometric()):
        out = [g(np.array([x]))[0] for x in range(8)]
        assert all(a >= b for a, b in zip(out, out[1:]))
        assert out[0] > 0


def test_productivity_rejects_negative_issues():
    with pytest.raises(ValueError):
        Geometric()(np.array([-1]))


# ----- arrivals & episode draws -----------------------------------------------------


def test_arrivals_from_uniforms():
    u = np.array([0.05, 0.5, 0.09, 0.95, 0.05])
    np.testing.assert_array_equal(Independent(0.1).from_uniforms(u, 4), [1, 0, 1, 0])
    np.testing.assert_array_equal(PerfectlyCorrelated(0.1).from_uniforms(u, 4), [1, 1, 1, 1])
    np.testing.assert_array_equal(
        Independent([0.0, 0.6, 0.0, 1.0]).from_uniforms(u, 4), [0, 1, 0, 1]
    )


def test_episode_draw_is_reproducible():
    a = draw_episode(7, 3, n=4, delta=0.98)
    b = draw_episode(7, 3, n=4, delta=0.98)
    c = draw_episode(7, 4, n=4, delta=0.98)
    assert a.length == b.length
    np.testing.assert_array_equal(a.uniforms, b.uniforms)
    assert not np.array_equal(a.uniforms[:1], c.uniforms[:1])


def test_episode_length_is_geometric_with_mean_one_over_one_minus_delta():
    lengths = np.array([draw_episode(1, i, n=2, delta=0.98).length for i in range(4000)])
    assert lengths.min() >= 1
    # mean 50, sd ~ 49.5 -> standard error ~ 0.8
    assert abs(lengths.mean() - 50) < 3.5
    # P(L = 1) = 1 - delta
    assert abs((lengths == 1).mean() - 0.02) < 0.01


def test_explicit_length():
    assert draw_episode(1, 0, n=4, delta=0.98, length=150).length == 150


# ----- game engine ------------------------------------------------------------------


def config(rule, prod=None, arrivals=None, n=4):
    return GameConfig(
        n=n,
        rule=rule,
        productivity=prod or Geometric(v=1.0, decay=0.5),
        arrivals=arrivals or Independent(0.1),
        delta=0.98,
    )


def test_production_and_coordination_transitions():
    cfg = config(pc(), n=2, arrivals=Independent(1.0))  # an issue every production period
    game = MeetingGame(cfg, draw_episode(0, 0, n=2, delta=0.98, length=4))

    r1 = game.step([True, True])  # tau = 0: coordination not allowed yet
    assert not r1.outcome and r1.tau == 0
    np.testing.assert_allclose(r1.payoffs, [1, 1])
    np.testing.assert_array_equal(r1.arrivals, [1, 1])
    s = game.state()
    assert s.tau == 1 and s.issues.tolist() == [1, 1]

    r2 = game.step([False, False])  # produce with one issue each
    np.testing.assert_allclose(r2.payoffs, [0.5, 0.5])
    assert game.state().issues.tolist() == [2, 2]

    r3 = game.step([True, False])  # PC: one vote suffices
    assert r3.outcome
    np.testing.assert_allclose(r3.payoffs, [0, 0])
    np.testing.assert_array_equal(r3.arrivals, [0, 0])
    s = game.state()
    assert s.tau == 0 and s.issues.tolist() == [0, 0]

    game.step([False, False])
    assert game.done
    with pytest.raises(RuntimeError):
        game.step([False, False])


def test_round_record_dict():
    game = MeetingGame(config(pc(), n=2), draw_episode(0, 0, n=2, delta=0.98, length=1))
    d = game.step([False, True]).as_dict()
    assert d["outcome"] == "P" and d["votes"] == [False, True] and d["welfare"] == 2.0


def test_rc_dominant_strategy_under_pc():
    """Under R&C Assumption 1, workers vote C iff they have an issue; under PC
    the team then coordinates iff anyone has an issue."""
    cfg = config(pc(), prod=Binary(1.0))
    draw = draw_episode(11, 0, n=4, delta=0.98, length=3000)
    hist = play_episode(cfg, draw, lambda s: s.issues > 0)
    for r in hist:
        assert r.outcome == bool((r.issues > 0).any())


def test_common_random_numbers_across_rules():
    draw = draw_episode(5, 0, n=4, delta=0.98, length=400)
    vote = lambda s: s.issues > 0  # noqa: E731
    h_pc = play_episode(config(pc()), draw, vote)
    h_pp = play_episode(config(pp()), draw, vote)
    both_produce = [(a, b) for a, b in zip(h_pc, h_pp) if not a.outcome and not b.outcome]
    assert len(both_produce) > 50
    for a, b in both_produce:
        np.testing.assert_array_equal(a.arrivals, b.arrivals)


def test_fixed_interval_long_run_output_matches_closed_form():
    """FI(T) with binary productivity and independent issues: each cycle has
    T-1 production periods (tau = 0..T-2) and one meeting, and
    P(x_i = 0 at tau = k) = (1-p)**k. Per-worker output per period is
    sum_{k=0}^{T-2} (1-p)**k / T."""
    T, p, n = 5, 0.2, 3
    cfg = config(fi(T), prod=Binary(1.0), arrivals=Independent(p), n=n)
    draw = draw_episode(3, 0, n=n, delta=0.98, length=T * 20000)
    hist = play_episode(cfg, draw, lambda s: np.zeros(n, dtype=bool))
    outcomes = [r.outcome for r in hist]
    assert outcomes[: 2 * T] == ([False] * (T - 1) + [True]) * 2
    simulated = np.mean([r.payoffs.mean() for r in hist])
    expected = sum((1 - p) ** k for k in range(T - 1)) / T
    assert abs(simulated - expected) < 0.01


def test_config_validation():
    with pytest.raises(ValueError):
        GameConfig(n=2, rule=pc(), productivity=Geometric(), arrivals=Independent(), delta=1.0)
    from meeting_game import hs

    with pytest.raises(ValueError):
        GameConfig(n=2, rule=hs(3), productivity=Geometric(), arrivals=Independent(), delta=0.9)
    game_cfg = config(pc(), n=2)
    with pytest.raises(ValueError):
        MeetingGame(game_cfg, draw_episode(0, 0, n=3, delta=0.98, length=2))
