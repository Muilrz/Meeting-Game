"""Issue arrival processes. At most one new issue per member per production
period (R&C Assumption 1(i)); no issues arrive during coordination periods.

Arrivals are computed from pre-drawn uniforms (see ``episode.EpisodeDraw``) so
that every experimental condition sees the same random shocks.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


class ArrivalProcess(ABC):
    @abstractmethod
    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        """Map one period's uniforms (length ``n + 1``) to new issues (shape ``(n,)``)."""

    @abstractmethod
    def marginal(self, n: int) -> np.ndarray:
        """Per-member probability of a new issue in a production period."""


@dataclass(frozen=True)
class Independent(ArrivalProcess):
    """Member i gets an issue with probability p_i, independently."""

    p: float | Sequence[float] = 0.1

    def marginal(self, n: int) -> np.ndarray:
        return np.broadcast_to(np.asarray(self.p, dtype=float), (n,)).copy()

    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        return (u[:n] < self.marginal(n)).astype(int)


@dataclass(frozen=True)
class PerfectlyCorrelated(ArrivalProcess):
    """With probability p every member gets one issue at once
    (R&C Table 6 and Proposition 6)."""

    p: float = 0.1

    def marginal(self, n: int) -> np.ndarray:
        return np.full(n, float(self.p))

    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        return np.full(n, int(u[n] < self.p))
