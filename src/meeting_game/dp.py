"""Dynamic-programming benchmarks for the Meeting Game (Phase 1.2).

Two benchmarks, both computed in the background and never shown to agents
(DECISIONS D-004):

* **First best (FB)** – the team-optimal policy with full knowledge of every
  member's issues (R&C eqs. 7–8). It depends on x only.
* **Rational equilibrium under a rule** – every member votes sincerely for the
  outcome that maximizes their *own* discounted output, assuming the rule and
  everyone's equilibrium strategies apply afterwards (R&C eqs. 5–6).
  - ``info="public"``: votes may depend on the whole issue vector x (R&C's
    setting; our public-information condition).
  - ``info="private"``: member i's vote depends only on (x_i, tau). Member i
    compares the *expected* value of C and P, averaging over the other members'
    issues with weights equal to how often each state is visited under the
    current strategies (discounted occupancy). This belief is an approximation:
    it conditions on (x_i, tau) but not on the member's whole past
    (DECISIONS D-010).

States are (x, tau) with x_i truncated at ``x_max`` (issues beyond it are
treated as ``x_max``) and tau capped at ``tau_cap`` (larger tau lumped
together). With binary productivity, ``x_max = 1`` is exact; for rules without
time limits and public information, ``tau_cap = 1`` is exact.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

from .game import GameConfig
from .rules import Rule

Info = Literal["public", "private"]
TIE_TOL = 1e-10  # R&C break ties in favor of coordination


# ----- state space ------------------------------------------------------------------


@dataclass(frozen=True)
class StateSpace:
    """Enumerated (x, tau) states for one ``GameConfig``.

    Attributes:
        xs: All issue vectors, shape (Gx, n); row 0 is x = 0.
        output: f_i(x_i) for every x, shape (Gx, n).
        succ: Index of min(x + xi, x_max) for every arrival pattern, shape (K, Gx).
        probs: Probability of each arrival pattern, shape (K,).
    """

    config: GameConfig
    x_max: int
    tau_cap: int
    xs: np.ndarray
    output: np.ndarray
    succ: np.ndarray
    probs: np.ndarray

    @property
    def n(self) -> int:
        return self.config.n

    @property
    def n_x(self) -> int:
        return self.xs.shape[0]

    @property
    def n_tau(self) -> int:
        return self.tau_cap + 1

    @property
    def taus(self) -> np.ndarray:
        return np.arange(self.n_tau)

    @property
    def next_tau(self) -> np.ndarray:
        return np.minimum(self.taus + 1, self.tau_cap)

    def x_index(self, x) -> int:
        x = np.minimum(np.asarray(x, dtype=int), self.x_max)
        return int(np.ravel_multi_index(tuple(x), (self.x_max + 1,) * self.n))


def build_space(config: GameConfig, x_max: int, tau_cap: int | None = None) -> StateSpace:
    """Enumerate states. ``tau_cap`` defaults to the largest tau the rule reads."""
    n = config.n
    if x_max < 1:
        raise ValueError("x_max must be >= 1")
    tau_cap = config.rule.tau_relevant if tau_cap is None else tau_cap
    if tau_cap < config.rule.tau_relevant:
        raise ValueError("tau_cap is below a time threshold of the rule")
    xs = np.array(list(itertools.product(range(x_max + 1), repeat=n)), dtype=int)
    output = config.productivity(xs)
    xi, probs = config.arrivals.patterns(n)
    nxt = np.minimum(xs[None, :, :] + xi[:, None, :], x_max)  # (K, Gx, n)
    succ = np.ravel_multi_index(tuple(np.moveaxis(nxt, -1, 0)), (x_max + 1,) * n)
    return StateSpace(config, x_max, tau_cap, xs, output, succ, probs)


# ----- policy evaluation ------------------------------------------------------------


def transition_matrix(space: StateSpace, outcome: np.ndarray) -> sp.csr_matrix:
    """Transition matrix over flattened states (x_index * n_tau + tau) when the
    team plays ``outcome`` (bool, shape (Gx, n_tau), True = C)."""
    nt = space.n_tau
    n_states = space.n_x * nt
    flat = np.asarray(outcome, dtype=bool).ravel()
    s = np.arange(n_states)
    x_of, tau_of = s // nt, s % nt

    prod_s = s[~flat]
    k = len(space.probs)
    rows_p = np.tile(prod_s, k)
    cols_p = (space.succ[:, x_of[prod_s]] * nt + space.next_tau[tau_of[prod_s]][None, :]).ravel()
    data_p = np.repeat(space.probs, len(prod_s))

    coord_s = s[flat]
    rows = np.concatenate([rows_p, coord_s])
    cols = np.concatenate([cols_p, np.zeros(len(coord_s), dtype=int)])
    data = np.concatenate([data_p, np.ones(len(coord_s))])
    return sp.csr_matrix((data, (rows, cols)), shape=(n_states, n_states))


def evaluate(space: StateSpace, outcome: np.ndarray) -> np.ndarray:
    """Each member's discounted value V_i(x, tau) under a team policy.

    Returns shape (n, Gx, n_tau). V_i = r_i + delta * P V_i with r_i = f_i(x_i)
    in production states and 0 in coordination states.
    """
    delta = space.config.delta
    nt = space.n_tau
    flat = np.asarray(outcome, dtype=bool).ravel()
    reward = np.repeat(space.output, nt, axis=0)  # (S, n)
    reward[flat] = 0.0
    a = sp.identity(len(flat), format="csc") - delta * transition_matrix(space, outcome).tocsc()
    v = splu(a).solve(reward)
    return v.T.reshape(space.n, space.n_x, nt)


def outcome_values(space: StateSpace, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Value to each member of the team producing vs coordinating *this* period,
    with the given values for the future (continuation values included).

    Returns (q_produce, q_coordinate), each shape (n, Gx, n_tau):
      q_produce[i]    = f_i(x_i) + delta * E[V_i(x + xi, tau + 1)]
      q_coordinate[i] = delta * V_i(0, 0)
    """
    delta = space.config.delta
    q_p = space.output.T[:, :, None] + delta * expected_next(space, values)
    q_c = np.broadcast_to(delta * values[:, 0:1, 0:1], q_p.shape).copy()
    return q_p, q_c


def expected_next(space: StateSpace, values: np.ndarray) -> np.ndarray:
    """E[V(x + xi, tau + 1)] after a production period, for values of shape
    (m, Gx, n_tau); returns the same shape."""
    future = values[:, :, space.next_tau]  # future[:, x, t] = V(x, next_tau[t])
    return sum(p * future[:, space.succ[j], :] for j, p in enumerate(space.probs))


def occupancy(space: StateSpace, outcome: np.ndarray) -> np.ndarray:
    """Discounted state occupancy from (x = 0, tau = 0), shape (Gx, n_tau),
    summing to 1. Under random termination with continuation probability delta
    it is the expected share of an episode's periods spent in each state."""
    delta = space.config.delta
    p = transition_matrix(space, outcome)
    a = (sp.identity(p.shape[0], format="csc") - delta * p.T.tocsc()).tocsc()
    e0 = np.zeros(p.shape[0])
    e0[0] = 1.0 - delta
    return splu(a).solve(e0).reshape(space.n_x, space.n_tau)


# ----- first best -------------------------------------------------------------------


@dataclass(frozen=True)
class FirstBest:
    coordinate: np.ndarray  # bool, shape (Gx,): FB coordinates in state x
    value: np.ndarray  # team value V_FB(x), shape (Gx,)
    space: StateSpace

    @property
    def v0(self) -> float:
        return float(self.value[0])


def first_best(config: GameConfig, x_max: int, max_iter: int = 200) -> FirstBest:
    """Team-optimal policy by policy iteration (R&C eqs. 7–8). The FB policy
    does not depend on tau, so it is solved on tau_cap = 1 and reported per x."""
    space = build_space(replace(config, rule=_ANY_RULE), x_max, tau_cap=1)
    team_out = space.output.sum(axis=1)
    coord = np.zeros(space.n_x, dtype=bool)
    for _ in range(max_iter):
        outcome = np.column_stack([np.zeros(space.n_x, dtype=bool), coord])
        team_v = evaluate(space, outcome).sum(axis=0)
        q_p = team_out + space.config.delta * expected_next(space, team_v[None])[0, :, 1]
        q_c = space.config.delta * team_v[0, 0]
        new = q_c >= q_p - TIE_TOL
        new[0] = False  # producing at x = 0 is always optimal (see module notes)
        if np.array_equal(new, coord):
            return FirstBest(coord, team_v[:, 1], space)
        coord = new
    raise RuntimeError("first-best policy iteration did not converge")


_ANY_RULE = Rule("FB", k=1)  # placeholder: FB ignores the rule


# ----- rule equilibria --------------------------------------------------------------


@dataclass(frozen=True)
class Equilibrium:
    votes: np.ndarray  # bool, shape (n, Gx, n_tau): member i prefers C
    outcome: np.ndarray  # bool, shape (Gx, n_tau): team coordinates
    values: np.ndarray  # V_i(x, tau), shape (n, Gx, n_tau)
    space: StateSpace
    info: Info
    converged: bool
    iterations: int

    @property
    def team_v0(self) -> float:
        """Total value of the team from the start of an episode, sum_i V_i(0, 0)."""
        return float(self.values[:, 0, 0].sum())


def rule_outcome(space: StateSpace, votes: np.ndarray) -> np.ndarray:
    """Team outcome in every state given votes of shape (n, Gx, n_tau)."""
    return space.config.rule.coordinate_many(np.moveaxis(votes, 0, -1), space.taus[None, :])


def solve_equilibrium(
    config: GameConfig,
    x_max: int,
    info: Info = "public",
    tau_cap: int | None = None,
    max_iter: int = 300,
) -> Equilibrium:
    """Sincere-voting Markov equilibrium under ``config.rule`` (R&C eq. 5).

    Iterates: outcome from votes -> members' values -> each member votes C iff
    the expected value of C is at least that of P. Starts from "vote C iff I
    have an issue" (R&C's equilibrium under binary productivity).
    """
    if tau_cap is None:
        tau_cap = config.rule.tau_relevant if info == "public" else max(40, config.rule.tau_relevant)
    space = build_space(config, x_max, tau_cap)
    votes = np.broadcast_to((space.xs.T > 0)[:, :, None], (space.n, space.n_x, space.n_tau)).copy()

    def best_response(v: np.ndarray) -> np.ndarray:
        outcome = rule_outcome(space, v)
        gain = np.subtract(*outcome_values(space, evaluate(space, outcome))[::-1])
        if info == "public":
            return gain >= -TIE_TOL
        return _private_votes(space, gain, occupancy(space, outcome), v)

    # 1) Simultaneous updates (everyone re-optimizes at once).
    seen: set[bytes] = set()
    it = 0
    converged = False
    for it in range(1, max_iter + 1):
        new = best_response(votes)
        if np.array_equal(new, votes):
            converged = True
            break
        if new.tobytes() in seen:  # cycling, e.g. members free-riding on each other's calls
            break
        seen.add(new.tobytes())
        votes = new

    # 2) Fallback: asynchronous updates, one member at a time. Can reach a pure
    #    equilibrium (possibly asymmetric) when simultaneous updates cycle.
    if not converged:
        seen.clear()
        for it in range(it + 1, it + 1 + max_iter):
            changed = False
            for i in range(space.n):
                new_i = best_response(votes)[i]
                if not np.array_equal(new_i, votes[i]):
                    votes = votes.copy()
                    votes[i] = new_i
                    changed = True
            if not changed:
                converged = True
                break
            if votes.tobytes() in seen:
                break
            seen.add(votes.tobytes())

    outcome = rule_outcome(space, votes)
    return Equilibrium(votes, outcome, evaluate(space, outcome), space, info, converged, it)


def _private_votes(
    space: StateSpace, gain: np.ndarray, occ: np.ndarray, previous: np.ndarray
) -> np.ndarray:
    """Member i votes C at (x_i, tau) iff the occupancy-weighted average gain of C
    over P, across states with that (x_i, tau), is >= 0. Unvisited (x_i, tau)
    keep their previous vote."""
    n, n_x, nt = gain.shape
    new = np.empty_like(previous)
    for i in range(n):
        xi = space.xs[:, i]
        num = np.zeros((space.x_max + 1, nt))
        den = np.zeros((space.x_max + 1, nt))
        np.add.at(num, xi, occ * gain[i])
        np.add.at(den, xi, occ)
        visited = den > 1e-14
        own = np.where(visited, num >= -TIE_TOL * np.maximum(den, 1e-300), False)
        vote_i = own[xi]  # (Gx, nt)
        new[i] = np.where(visited[xi], vote_i, previous[i])
    return new


# ----- rules with no worker input ---------------------------------------------------


def rule_value(config: GameConfig, x_max: int, tau_cap: int | None = None) -> float:
    """Team value of a rule whose outcome does not depend on votes (e.g. FI)."""
    space = build_space(config, x_max, tau_cap)
    outcome = rule_outcome(space, np.zeros((space.n, space.n_x, space.n_tau), dtype=bool))
    return float(evaluate(space, outcome)[:, 0, 0].sum())


def best_cycle(
    make_rule, config: GameConfig, x_max: int, cycles=range(2, 51), info: Info = "public"
) -> tuple[int, float]:
    """Best cycle length T for a rule family (FI, PC-Cmin, PP-Cmax, ...).

    ``make_rule(T)`` returns the rule; vote-free rules are evaluated directly,
    worker-driven ones at their rational equilibrium. Returns (T*, team value).
    """
    best_t, best_v = None, -np.inf
    for t in cycles:
        rule = make_rule(t)
        cfg = replace(config, rule=rule)
        if rule.k is None:
            v = rule_value(cfg, x_max)
        else:
            v = solve_equilibrium(cfg, x_max, info=info).team_v0
        if v > best_v + 1e-12:
            best_t, best_v = t, v
    return best_t, best_v
