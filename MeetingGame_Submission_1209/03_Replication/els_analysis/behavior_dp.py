"""Exact dynamic programming for *stochastic* (behavioural) team policies.

The project's dp.py evaluates deterministic outcome maps. Behavioural agents
vote C with a probability, so here the team meets with probability q(x, tau)
and every value is an expectation over that. Used by Task 2 (continuation
values under the LLM team's own behaviour) and Task 3 (behavioural simulator,
quantal-response fixed points, orchestrator MDP).

Mechanism u = (K, m, M): meet iff tau >= 1 and ([tau >= m and #C >= K] or
[tau >= M]); M = None means no forced meeting. K = 0 is not used.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

from meeting_game import rules as R
from meeting_game.dp import StateSpace, build_space

import common


@dataclass(frozen=True)
class Mech:
    K: int = 1          # votes needed
    m: int = 1          # minimum production rounds before a vote can trigger
    M: int | None = None  # forced meeting at tau >= M
    info: str = "public"
    theta: float = 0.0  # reward-shaping strength (Task 3 scenario only)
    voters: tuple[int, ...] | None = None  # None = all members vote (HS: one voter)

    @property
    def label(self) -> str:
        s = f"K{self.K}"
        if self.m > 1:
            s += f"-m{self.m}"
        if self.M is not None:
            s += f"-M{self.M}"
        s += f"-{self.info[:3]}"
        if self.theta:
            s += f"-th{self.theta:g}"
        if self.voters is not None:
            s = "HS-" + s
        return s


def space(tau_cap: int = 15) -> StateSpace:
    return build_space(common.config(R.pc()), common.X_MAX, tau_cap=tau_cap)


@dataclass
class Prepared:
    """Precomputed pieces of a state space."""

    sp: StateSpace
    p_prod: sp.csr_matrix  # transition if the team produces everywhere
    own: np.ndarray        # (n, S) own issues of member i
    oth_with: np.ndarray   # (n, S) other members with >= 1 issue
    oth_total: np.ndarray  # (n, S) total issues of the others
    tau: np.ndarray        # (S,)
    x_idx: np.ndarray      # (S,)
    out: np.ndarray        # (n, S) f_i(x_i)


def prepare(s: StateSpace) -> Prepared:
    nt = s.n_tau
    S = s.n_x * nt
    st = np.arange(S)
    x_of, t_of = st // nt, st % nt
    k = len(s.probs)
    rows = np.tile(st, k)
    cols = (s.succ[:, x_of] * nt + s.next_tau[t_of][None, :]).ravel()
    data = np.repeat(s.probs, S)
    p_prod = sp.csr_matrix((data, (rows, cols)), shape=(S, S))
    xs = s.xs[x_of]  # (S, n)
    own = xs.T
    with_ = (xs > 0).sum(1)[None, :] - (own > 0)
    tot = xs.sum(1)[None, :] - own
    return Prepared(s, p_prod, own, with_, tot, t_of, x_of, s.output[x_of].T)


def team_meet_prob(pr: Prepared, p: np.ndarray, mech: Mech) -> np.ndarray:
    """P(team meets) per state given independent vote probabilities p (n, S)."""
    return meet_and_votes(pr, p, mech)[0]


def meet_and_votes(pr: Prepared, p: np.ndarray, mech: Mech) -> tuple[np.ndarray, np.ndarray]:
    """(q, E[#C votes x 1{meet}]) per state, votes independent given the state."""
    n, S = p.shape
    members = range(n) if mech.voters is None else mech.voters
    # Poisson-binomial distribution of the number of C votes among the voters
    dist = np.zeros((n + 1, S))
    dist[0] = 1.0
    for i in members:
        new = dist * (1 - p[i])
        new[1:] += dist[:-1] * p[i]
        dist = new
    vote_meet = dist[mech.K:].sum(0)
    ev_vote_meet = (np.arange(n + 1)[mech.K:, None] * dist[mech.K:]).sum(0)
    tau = pr.tau
    q = np.where(tau >= mech.m, vote_meet, 0.0)
    ev = np.where(tau >= mech.m, ev_vote_meet, 0.0)
    if mech.M is not None:
        q = np.where(tau >= mech.M, 1.0, q)
        ev = np.where(tau >= mech.M, p[list(members)].sum(0), ev)
    q = np.where(tau >= 1, q, 0.0)
    ev = np.where(tau >= 1, ev, 0.0)
    return q, ev


def _tri_solve(A: sp.spmatrix, b: np.ndarray) -> np.ndarray:
    """Solve a triangular sparse system (no fill-in with the natural ordering)."""
    lu = splu(A.tocsc(), permc_spec="NATURAL", diag_pivot_thresh=0.0, options={"SymmetricMode": True})
    return lu.solve(b)


def evaluate(pr: Prepared, q: np.ndarray, reward: np.ndarray | None = None, premultiplied: bool = False) -> np.ndarray:
    """V_i(s) for every member (n, S) when the team meets with probability q(s).

    reward: (m, S) per-period payoff in production periods (default f_i(x_i)).

    Production moves (x, tau) weakly upward, so A = I - delta diag(1-q) P_prod is
    upper triangular in the flat order. The jump to (0, 0) after a meeting is
    handled by superposition: V = A^-1 r + delta V(0) A^-1 q.
    """
    delta = pr.sp.config.delta
    r = pr.out if reward is None else reward
    if not premultiplied:  # reward is earned in production periods only
        r = r * (1 - q)[None, :]
    A = sp.identity(len(q), format="csr") - delta * (sp.diags(1 - q) @ pr.p_prod)
    X = _tri_solve(A, np.column_stack([r.T, q]))
    xr, xq = X[:, :-1], X[:, -1]
    v0 = xr[0] / (1 - delta * xq[0])
    return (xr + delta * xq[:, None] * v0[None, :]).T


def gains(pr: Prepared, V: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """dpi_i(s) = Q^C_i - Q^P_i and dW(s), with continuation values V (n, S)."""
    delta = pr.sp.config.delta
    qc = delta * V[:, 0][:, None]
    qp = pr.out + delta * (pr.p_prod @ V.T).T
    dpi = qc - qp
    return dpi, dpi.sum(0)


def occupancy(pr: Prepared, q: np.ndarray) -> np.ndarray:
    """Discounted occupancy from (0, 0); sums to 1 (share of periods).

    occ = (1-delta) e0 + delta P^T occ with P = diag(1-q) P_prod + q e0^T; the
    first part is lower triangular, the meeting jump is a rank-one term.
    """
    delta = pr.sp.config.delta
    S = len(q)
    Bm = sp.identity(S, format="csr") - delta * (pr.p_prod.T @ sp.diags(1 - q))
    e0 = np.zeros(S)
    e0[0] = 1.0
    y = _tri_solve(Bm, e0)
    c = (1 - delta) / (1 - delta * float(q @ y))
    return c * y


def fb_need(pr: Prepared) -> np.ndarray:
    """First best coordinates in this state (and tau >= 1): 'a meeting is needed'."""
    fb = common.fb_ref()
    return fb.coordinate[pr.x_idx, np.minimum(pr.tau, 1)] & (pr.tau >= 1)


def state_index(pr: Prepared, issues, tau) -> np.ndarray:
    """Flat state index for arrays of issue vectors (N, n) and taus (N,)."""
    s = pr.sp
    x = np.minimum(np.asarray(issues, dtype=int), s.x_max)
    xi = np.ravel_multi_index(tuple(x.T), (s.x_max + 1,) * s.n)
    t = np.minimum(np.asarray(tau, dtype=int), s.tau_cap)
    return xi * s.n_tau + t


def private_average(pr: Prepared, values: np.ndarray, occ: np.ndarray) -> np.ndarray:
    """Replace values (n, S) by their occupancy-weighted mean given (x_i, tau),
    i.e. what a member who only sees own issues and tau can expect."""
    s = pr.sp
    out = np.empty_like(values)
    nt = s.n_tau
    for i in range(values.shape[0]):
        key = np.minimum(pr.own[i], s.x_max) * nt + pr.tau
        nk = (s.x_max + 1) * nt
        num = np.bincount(key, weights=occ * values[i], minlength=nk)
        den = np.bincount(key, weights=occ, minlength=nk)
        # unvisited (x_i, tau): fall back to the unweighted mean
        num0 = np.bincount(key, weights=values[i], minlength=nk)
        den0 = np.bincount(key, minlength=nk)
        mean = np.where(den > 1e-12, num / np.maximum(den, 1e-300), num0 / np.maximum(den0, 1))
        out[i] = mean[key]
    return out


def summarize_policy(pr: Prepared, q: np.ndarray, p: np.ndarray, mech: Mech, fb_need: np.ndarray,
                     fb_dw: np.ndarray = None, ev: np.ndarray | None = None) -> dict:
    """Stationary (discounted-occupancy) metrics of a behavioural policy."""
    occ = occupancy(pr, q)
    team_out = pr.out.sum(0)
    el = pr.tau >= 1
    welfare = float((occ * (1 - q) * team_out).sum())
    meet = float((occ * q).sum())
    votes = float((occ[el] * p[:, el].sum(0)).sum() / (occ[el].sum() * pr.out.shape[0]))
    need = fb_need & el
    missed = float((occ * need * (1 - q)).sum() / max((occ * need).sum(), 1e-12))
    false = float((occ * q * ~need).sum() / max(meet, 1e-12))
    backlog = float((occ * pr.own.sum(0)).sum())
    has_issue = pr.own.sum(0) > 0
    repair_precision = float((occ * q * has_issue).sum() / max(meet, 1e-12))
    # issues cleared per arrival: cleared = occ*q*backlog; arrivals = occ*(1-q)*n*p
    arrivals = float((occ * (1 - q)).sum() * pr.out.shape[0] * common.P)
    cleared = float((occ * q * pr.own.sum(0)).sum())
    if ev is None:
        _, ev = meet_and_votes(pr, p, mech)
    conv = float((occ[el] * ev[el]).sum() / max((occ[el] * p[:, el].sum(0)).sum(), 1e-12))
    return {"welfare_per_round": welfare, "team_coord_rate": meet, "individual_coord_rate": votes,
            "missed_coord_rate": missed, "false_coord_rate": false, "mean_backlog": backlog,
            "repair_precision": repair_precision, "repair_coverage_approx": cleared / max(arrivals, 1e-12),
            "vote_conversion": conv}
