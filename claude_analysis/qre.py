"""Behavioural team policies built from the structural logit (Task 2 -> Task 3).

A member votes C with probability

    p_i(s) = sigmoid( b0 + b_tau1 * 1{tau = 1} + lam * [ (1 - a) * dpi_i(s) + a * dW(s) ] )

where dpi, dW are the gains from meeting now *under the team's own policy*
(continuation values computed by exact DP), and, with private information,
averaged over the other members' issues given (x_i, tau) using the policy's
own state occupancy. Solving for p is a logit quantal-response fixed point.
It is how the estimated (alpha, lambda) are carried to mechanisms that were
never run with LLM agents.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import behavior_dp as B


@dataclass(frozen=True)
class Params:
    alpha: float | np.ndarray  # scalar, or one value per member (heterogeneous team)
    lam: float | np.ndarray
    b0: float | np.ndarray
    b_tau1: float | np.ndarray = 0.0


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))


def utility_weights(alpha: float, theta: float, n: int) -> tuple[float, float]:
    """Weights on (dpi_i, dW) after reward shaping with strength theta.

    Shaped utility = (1-theta) U_i + theta * mean_j U_j with
    U_i = (1-alpha) pi_i + alpha W. Since mean_j pi_j = W / n,
    weight on pi_i = (1-theta)(1-alpha); weight on W = (1-theta) alpha + theta((1-alpha)/n + alpha).
    """
    w_pi = (1 - theta) * (1 - alpha)
    w_w = (1 - theta) * alpha + theta * ((1 - alpha) / n + alpha)
    return w_pi, w_w


def solve(pr: B.Prepared, mech: B.Mech, par: Params, p0: np.ndarray | None = None,
          damping: float = 0.5, tol: float = 1e-7, max_iter: int = 500):
    """Fixed point p = Lambda(gains(p)). Returns (p, q, V, info dict)."""
    n, S = pr.out.shape
    alpha = np.broadcast_to(np.asarray(par.alpha, dtype=float), (n,))
    lam = np.broadcast_to(np.asarray(par.lam, dtype=float), (n,))
    w_pi, w_w = utility_weights(alpha, mech.theta, n)  # (n,) each
    base = (np.broadcast_to(np.asarray(par.b0, dtype=float), (n,))[:, None]
            + np.broadcast_to(np.asarray(par.b_tau1, dtype=float), (n,))[:, None] * (pr.tau == 1)[None, :])
    p = np.full((n, S), 0.2) if p0 is None else p0.copy()
    it, diff = 0, np.inf
    for it in range(1, max_iter + 1):
        q = B.team_meet_prob(pr, p, mech)
        V = B.evaluate(pr, q)
        dpi, dw = B.gains(pr, V)
        g = w_pi[:, None] * dpi + w_w[:, None] * dw[None, :]
        if mech.info == "private":
            g = B.private_average(pr, g, B.occupancy(pr, q))
        new = sigmoid(base + lam[:, None] * g)
        diff = np.abs(new - p).max()
        # heavier damping if the plain iteration keeps oscillating
        dmp = damping if it < 100 else (0.85 if it < 300 else 0.97)
        p = dmp * p + (1 - dmp) * new
        if diff < tol:
            break
    q = B.team_meet_prob(pr, p, mech)
    V = B.evaluate(pr, q)
    return p, q, V, {"iterations": it, "max_change": float(diff), "converged": bool(diff < tol)}
