"""Productivity functions f_i(x_i): output of member i with x_i accumulated issues.

All satisfy f_i(0) = v_i > 0 and are non-increasing in x_i. Parameters may be
scalars (homogeneous team) or length-n sequences (heterogeneous team).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

Param = float | Sequence[float]


class Productivity(ABC):
    """Maps an issue vector ``x`` (shape ``(n,)``) to per-member output."""

    v: Param

    def __call__(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x)
        if np.any(x < 0):
            raise ValueError("issue counts must be non-negative")
        return self._f(x.astype(float))

    @abstractmethod
    def _f(self, x: np.ndarray) -> np.ndarray: ...

    def max_output(self, n: int) -> np.ndarray:
        """f_i(0) for each member."""
        return self(np.zeros(n, dtype=int))


def _arr(p: Param) -> np.ndarray:
    return np.asarray(p, dtype=float)


@dataclass(frozen=True)
class Binary(Productivity):
    """R&C Assumption 1(ii): v if no issue, else ``base`` (0 in the main model,
    b > 0 in R&C Appendix B)."""

    v: Param = 1.0
    base: Param = 0.0

    def _f(self, x: np.ndarray) -> np.ndarray:
        return np.where(x == 0, _arr(self.v), _arr(self.base))


@dataclass(frozen=True)
class Threshold(Productivity):
    """Fully productive while x <= ``tolerance`` issues, zero beyond
    (R&C Table 6 variant)."""

    v: Param = 1.0
    tolerance: Param = 0

    def _f(self, x: np.ndarray) -> np.ndarray:
        return np.where(x <= _arr(self.tolerance), _arr(self.v), 0.0)


@dataclass(frozen=True)
class Linear(Productivity):
    """v * max(0, 1 - x / zero_at): linear decline reaching 0 at ``zero_at``
    issues (R&C Table 6 variant)."""

    v: Param = 1.0
    zero_at: Param = 5.0

    def _f(self, x: np.ndarray) -> np.ndarray:
        return _arr(self.v) * np.clip(1.0 - x / _arr(self.zero_at), 0.0, None)


@dataclass(frozen=True)
class Tabular(Productivity):
    """Output given by a table: f(x) = values[min(x, len(values) - 1)].

    The last entry applies to every larger issue count. ``values`` is a
    sequence (same for every member) or one sequence per member.
    """

    values: Sequence[float] | Sequence[Sequence[float]] = (1.0, 0.0)

    def __post_init__(self) -> None:
        t = np.asarray(self.values, dtype=float)
        if t.ndim not in (1, 2) or t.shape[-1] < 1:
            raise ValueError("values must be a non-empty 1-D or 2-D table")
        if np.any(np.diff(t, axis=-1) > 0) or np.any(t[..., 0] <= 0):
            raise ValueError("table must start positive and be non-increasing")

    @property
    def v(self) -> np.ndarray:  # type: ignore[override]
        return np.asarray(self.values, dtype=float)[..., 0]

    def _f(self, x: np.ndarray) -> np.ndarray:
        t = np.asarray(self.values, dtype=float)
        idx = np.minimum(x.astype(int), t.shape[-1] - 1)
        if t.ndim == 1:
            return t[idx]
        members = np.broadcast_to(np.arange(t.shape[0]), idx.shape)
        return t[members, idx]


@dataclass(frozen=True)
class Geometric(Productivity):
    """v * decay**x: each issue cuts output by a constant fraction. Main
    experiment specification (DECISIONS D-002)."""

    v: Param = 1.0
    decay: Param = 0.5

    def __post_init__(self) -> None:
        d = _arr(self.decay)
        if np.any((d < 0) | (d > 1)):
            raise ValueError("decay must lie in [0, 1]")

    def _f(self, x: np.ndarray) -> np.ndarray:
        return _arr(self.v) * _arr(self.decay) ** x
