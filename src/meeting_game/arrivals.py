"""Issue arrival processes. At most one new issue per member per production
period (R&C Assumption 1(i)); no issues arrive during coordination periods.

Arrivals are computed from pre-drawn uniforms (see ``episode.EpisodeDraw``) so
that every experimental condition sees the same random shocks. Each process
also exposes its full distribution (``patterns``) for the dynamic programs.
"""

from __future__ import annotations

import itertools
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


class ArrivalProcess(ABC):
    @abstractmethod
    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        """Map one period's uniforms (length ``n + 1``) to new issues (shape ``(n,)``)."""

    @abstractmethod
    def patterns(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        """All possible arrival vectors (shape ``(K, n)``) and their probabilities
        (shape ``(K,)``, summing to 1). Zero-probability patterns are dropped."""

    def marginal(self, n: int) -> np.ndarray:
        """Per-member probability of a new issue in a production period."""
        xi, prob = self.patterns(n)
        return prob @ xi


@dataclass(frozen=True)
class Independent(ArrivalProcess):
    """Member i gets an issue with probability p_i, independently."""

    p: float | Sequence[float] = 0.1

    def _p(self, n: int) -> np.ndarray:
        p = np.broadcast_to(np.asarray(self.p, dtype=float), (n,)).copy()
        if np.any((p < 0) | (p > 1)):
            raise ValueError("probabilities must lie in [0, 1]")
        return p

    def marginal(self, n: int) -> np.ndarray:
        return self._p(n)

    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        return (u[:n] < self._p(n)).astype(int)

    def patterns(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        p = self._p(n)
        xi = np.array(list(itertools.product([0, 1], repeat=n)), dtype=int)
        prob = np.prod(np.where(xi == 1, p, 1.0 - p), axis=1)
        keep = prob > 0
        return xi[keep], prob[keep]


@dataclass(frozen=True)
class PerfectlyCorrelated(ArrivalProcess):
    """With probability p every member gets one issue at once
    (R&C Table 6 and Proposition 6)."""

    p: float = 0.1

    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        return np.full(n, int(u[n] < self.p))

    def patterns(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        xi = np.array([np.zeros(n, dtype=int), np.ones(n, dtype=int)])
        prob = np.array([1.0 - self.p, self.p])
        keep = prob > 0
        return xi[keep], prob[keep]


@dataclass(frozen=True)
class Joint(ArrivalProcess):
    """Arbitrary joint distribution over 0/1 arrival vectors, e.g. R&C Table 6's
    P[1,0], P[0,1], P[1,1], P[0,0]. Sampled from the shared last uniform."""

    vectors: tuple[tuple[int, ...], ...]
    probs: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.vectors) != len(self.probs):
            raise ValueError("need one probability per arrival vector")
        if abs(sum(self.probs) - 1.0) > 1e-9 or min(self.probs) < 0:
            raise ValueError("probabilities must be non-negative and sum to 1")
        if any(v not in (0, 1) for vec in self.vectors for v in vec):
            raise ValueError("at most one issue per member per period")

    def patterns(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        xi = np.array(self.vectors, dtype=int)
        if xi.shape[1] != n:
            raise ValueError("arrival vectors do not match team size")
        prob = np.array(self.probs, dtype=float)
        keep = prob > 0
        return xi[keep], prob[keep]

    def from_uniforms(self, u: np.ndarray, n: int) -> np.ndarray:
        xi, prob = self.patterns(n)
        k = int(np.searchsorted(np.cumsum(prob), u[n], side="right"))
        return xi[min(k, len(prob) - 1)].copy()
