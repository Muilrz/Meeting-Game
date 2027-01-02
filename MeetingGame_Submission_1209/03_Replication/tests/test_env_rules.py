"""Rules must match R&C Table 2 literally, plus non-triviality and monotonicity."""

import itertools

import pytest

from meeting_game import rules as R

N = 3
TAUS = range(0, 8)
VOTE_VECTORS = list(itertools.product([False, True], repeat=N))


def n_c(a, idx=None):
    idx = range(len(a)) if idx is None else idx
    return sum(a[i] for i in idx)


def n_p(a, idx=None):
    idx = range(len(a)) if idx is None else idx
    return sum(not a[i] for i in idx)


# Literal transcriptions of R&C Table 2 (True = C), with the paper's
# non-triviality requirement A(a, 0) = P applied on top.
ORACLES = {
    "PC": (R.pc(), lambda a, t: n_c(a) >= 1),
    "PP": (R.pp(), lambda a, t: not (n_p(a) >= 1)),
    "HS1": (R.hs(1), lambda a, t: a[1]),
    "2SV": (R.ksv(2), lambda a, t: n_c(a) >= 2),
    "2SV[0,2]": (R.ksv(2, voters=[0, 2]), lambda a, t: n_c(a, [0, 2]) >= 2),
    "FI4": (R.fi(4), lambda a, t: t >= 3),
    "FI2": (R.fi(2), lambda a, t: t >= 1),
    "PC-Cmin3": (R.pc_cmin(3), lambda a, t: t >= 2 and n_c(a) >= 1),
    "PP-Cmax3": (R.pp_cmax(3), lambda a, t: not (t < 2 and n_p(a) >= 1)),
    "HS0-Cmin4": (R.hs_cmin(4, j=0), lambda a, t: t >= 3 and a[0]),
    "HS0-Cmax4": (R.hs_cmax(4, j=0), lambda a, t: not (t < 3 and not a[0])),
}


@pytest.mark.parametrize("name", ORACLES)
def test_rule_matches_rc_table2(name):
    rule, oracle = ORACLES[name]
    for a in VOTE_VECTORS:
        for t in TAUS:
            expected = oracle(a, t) and t >= 1
            assert rule.coordinate(a, t) == expected, (name, a, t)


@pytest.mark.parametrize("name", ORACLES)
def test_coordination_always_followed_by_production(name):
    rule, _ = ORACLES[name]
    assert not any(rule.coordinate(a, 0) for a in VOTE_VECTORS)


@pytest.mark.parametrize("name", ORACLES)
def test_rules_are_monotone(name):
    """R&C: if C at (a, t), then C at any superset of C votes and any t' >= t."""
    rule, _ = ORACLES[name]
    for a in VOTE_VECTORS:
        for t in TAUS:
            if not rule.coordinate(a, t):
                continue
            for b in VOTE_VECTORS:
                if all(bi or not ai for ai, bi in zip(a, b)):
                    for t2 in TAUS:
                        if t2 >= t:
                            assert rule.coordinate(b, t2), (name, a, t, b, t2)


def test_pp_needs_every_vote():
    rule = R.pp()
    assert rule.coordinate([True] * 4, 1)
    assert not rule.coordinate([True, True, True, False], 1)


def test_invalid_rules_rejected():
    with pytest.raises(ValueError):
        R.Rule("bad", k=0)
    with pytest.raises(ValueError):
        R.Rule("never", k=None)
    with pytest.raises(ValueError):
        R.fi(1)
    with pytest.raises(ValueError):
        R.Rule("bad-m", k=1, m=0)
