"""Counterfactual values of coordinating vs producing (Phase 1.3).

For any logged state (x, tau), a *reference* gives the value to each member and
to the team of the team coordinating now versus producing now, including the
continuation value (what happens afterwards):

    dpi_i = Q_i^C(s) - Q_i^P(s)          individual gain from coordinating
    dW    = sum_i dpi_i                   team gain from coordinating

The continuation value depends on how the future is assumed to be played, so
each reference fixes a future policy:

* ``first_best_reference``: the team plays the first best afterwards. Its dW
  defines whether a meeting is *needed* (the FB coordinates there), which the
  false / missed coordination metrics use.
* ``equilibrium_reference``: everyone plays the rule's rational equilibrium
  afterwards (public or private information).

All values are computed with full knowledge of the state (researcher's view),
never shown to agents. States with issue counts above ``x_max`` are looked up
at ``x_max`` and flagged.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .dp import (
    Info,
    StateSpace,
    evaluate,
    first_best,
    outcome_values,
    solve_equilibrium,
)
from .game import GameConfig, Policy, State

DEFAULT_X_MAX = 6  # DECISIONS D-011


@dataclass(frozen=True)
class Gains:
    """Counterfactual gains from coordinating now, for one state."""

    dpi: np.ndarray  # shape (n,), individual gains Q_i^C - Q_i^P
    dw: float  # team gain
    truncated: bool  # some x_i exceeded x_max and was looked up at x_max


@dataclass(frozen=True)
class Reference:
    """Q-values of C vs P under a fixed future policy.

    Attributes:
        name: Label, e.g. "FB" or "EQ-PC-public".
        space: State space the values live on.
        q_produce, q_coordinate: Shape (n, Gx, n_tau).
        coordinate: The reference policy's own outcome per state, shape (Gx, n_tau).
        votes: Per-member votes of the reference policy, shape (n, Gx, n_tau).
    """

    name: str
    space: StateSpace
    q_produce: np.ndarray
    q_coordinate: np.ndarray
    coordinate: np.ndarray
    votes: np.ndarray

    def _locate(self, issues, tau: int) -> tuple[int, int, bool]:
        x = np.asarray(issues, dtype=int)
        truncated = bool((x > self.space.x_max).any())
        return self.space.x_index(x), min(int(tau), self.space.tau_cap), truncated

    def gains(self, issues, tau: int) -> Gains:
        xi, t, truncated = self._locate(issues, tau)
        dpi = self.q_coordinate[:, xi, t] - self.q_produce[:, xi, t]
        return Gains(dpi=dpi, dw=float(dpi.sum()), truncated=truncated)

    def prescribes_coordination(self, issues, tau: int) -> bool:
        """Whether the reference policy itself coordinates in this state."""
        xi, t, _ = self._locate(issues, tau)
        return bool(self.coordinate[xi, t])

    def policy(self) -> Policy:
        """The reference policy as per-member votes, for ``play_episode``."""

        def act(state: State) -> np.ndarray:
            xi, t, _ = self._locate(state.issues, state.tau)
            return self.votes[:, xi, t]

        return act


def reference_from_outcome(
    name: str, space: StateSpace, coordinate: np.ndarray, votes: np.ndarray | None = None
) -> Reference:
    """Build a reference from any team policy given as an outcome map."""
    coordinate = np.asarray(coordinate, dtype=bool)
    q_p, q_c = outcome_values(space, evaluate(space, coordinate))
    if votes is None:
        votes = np.broadcast_to(coordinate[None], (space.n, *coordinate.shape)).copy()
    return Reference(name, space, q_p, q_c, coordinate, votes)


def first_best_reference(config: GameConfig, x_max: int = DEFAULT_X_MAX) -> Reference:
    """Future play follows the first best. ``prescribes_coordination`` is the FB
    decision, i.e. whether a meeting is needed in that state. Its votes are
    unanimous, so playing them under any worker-driven rule reproduces the FB."""
    fb = first_best(config, x_max)
    coordinate = np.column_stack([np.zeros(fb.space.n_x, dtype=bool), fb.coordinate])
    return reference_from_outcome("FB", fb.space, coordinate)


def equilibrium_reference(
    config: GameConfig, x_max: int = DEFAULT_X_MAX, info: Info = "public", tau_cap: int | None = None
) -> Reference:
    """Future play follows the rational equilibrium of ``config.rule``."""
    eq = solve_equilibrium(config, x_max, info=info, tau_cap=tau_cap)
    if not eq.converged:
        raise RuntimeError(f"equilibrium for {config.rule.name} ({info}) did not converge")
    q_p, q_c = outcome_values(eq.space, eq.values)
    return Reference(
        f"EQ-{config.rule.name}-{info}", eq.space, q_p, q_c, eq.outcome, eq.votes
    )
