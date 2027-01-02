"""Coordination scheduling rules (Roels & Corbett 2024, Table 2).

Every rule is an instance of one parameterized form:

    Y = C  <=>  tau >= 1  and  ( [tau >= m and #{i in S: a_i = C} >= K]  or  [tau >= M] )

``tau >= 1`` is R&C's non-triviality requirement: coordination is always
followed by at least one production period.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

ALL: Literal["all"] = "all"


@dataclass(frozen=True)
class Rule:
    """A coordination scheduling rule.

    Attributes:
        name: Label used in logs and tables.
        k: Votes for C needed among ``voters``. ``"all"`` means every voter;
            ``None`` means votes can never trigger coordination.
        m: Minimum ``tau`` for a vote to trigger coordination (floored at 1).
        big_m: ``tau`` at which coordination is forced regardless of votes;
            ``None`` means never forced.
        voters: Indices of members whose votes count; ``None`` means everyone.
    """

    name: str
    k: int | Literal["all"] | None
    m: int = 1
    big_m: int | None = None
    voters: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        if isinstance(self.k, int) and self.k < 1:
            raise ValueError("k must be >= 1, 'all', or None")
        if self.m < 1:
            raise ValueError("m must be >= 1 (coordination must follow production)")
        if self.big_m is not None and self.big_m < 1:
            raise ValueError("big_m must be >= 1")
        if self.k is None and self.big_m is None:
            raise ValueError("a rule with k=None needs big_m, otherwise it never coordinates")

    def votes_needed(self, n: int) -> int | None:
        """Number of C votes that triggers coordination in a team of ``n``."""
        n_voters = n if self.voters is None else len(self.voters)
        if self.k is None:
            return None
        if self.k == ALL:
            return n_voters
        return self.k

    def coordinate(self, votes: Sequence[bool], tau: int) -> bool:
        """Team outcome: True for coordination (C), False for production (P).

        Args:
            votes: One entry per member, True if that member prefers C.
            tau: Periods since the last coordination (0 right after one).
        """
        if tau < 1:
            return False
        if self.big_m is not None and tau >= self.big_m:
            return True
        needed = self.votes_needed(len(votes))
        if needed is None or tau < self.m:
            return False
        idx = range(len(votes)) if self.voters is None else self.voters
        return sum(bool(votes[i]) for i in idx) >= needed

    def coordinate_many(self, votes: np.ndarray, tau: np.ndarray) -> np.ndarray:
        """Vectorized ``coordinate``: ``votes`` has shape ``(..., n)``, ``tau``
        broadcasts against ``votes[..., 0]``; returns a bool array."""
        votes = np.asarray(votes, dtype=bool)
        tau = np.asarray(tau)
        n = votes.shape[-1]
        out = np.zeros(np.broadcast_shapes(votes.shape[:-1], tau.shape), dtype=bool)
        needed = self.votes_needed(n)
        if needed is not None:
            cols = votes if self.voters is None else votes[..., list(self.voters)]
            out |= (cols.sum(axis=-1) >= needed) & (tau >= self.m)
        if self.big_m is not None:
            out |= tau >= self.big_m
        return out & (tau >= 1)

    @property
    def tau_relevant(self) -> int:
        """Largest tau threshold the rule looks at; for larger tau the rule
        behaves the same, so DP state spaces can cap tau here."""
        return max(1, self.m, self.big_m or 1)


# ----- Named rules from R&C Table 2 -------------------------------------------------


def pc() -> Rule:
    """Preemptive Coordination: coordinate iff anyone wants to."""
    return Rule("PC", k=1)


def pp() -> Rule:
    """Preemptive Production: produce iff anyone wants to (all must vote C)."""
    return Rule("PP", k=ALL)


def hs(j: int = 0) -> Rule:
    """Hierarchical Structure: worker ``j`` decides."""
    return Rule(f"HS{j}", k=1, voters=(j,))


def ksv(k: int, voters: Sequence[int] | None = None) -> Rule:
    """k-out-of-S votes: coordinate iff at least ``k`` voters in S want to."""
    v = None if voters is None else tuple(voters)
    label = "all" if v is None else ",".join(map(str, v))
    return Rule(f"{k}SV[{label}]", k=k, voters=v)


def fi(t: int) -> Rule:
    """Fixed Interval: coordinate every ``t >= 2`` periods (C iff tau >= t-1)."""
    _check_cycle(t)
    return Rule(f"FI{t}", k=None, big_m=t - 1)


def pc_cmin(t: int) -> Rule:
    """PC with minimum cycle duration ``t``."""
    _check_cycle(t)
    return Rule(f"PC-Cmin{t}", k=1, m=t - 1)


def pp_cmax(t: int) -> Rule:
    """PP with maximum cycle duration ``t``."""
    _check_cycle(t)
    return Rule(f"PP-Cmax{t}", k=ALL, big_m=t - 1)


def hs_cmin(t: int, j: int = 0) -> Rule:
    """HS (worker ``j``) with minimum cycle duration ``t``."""
    _check_cycle(t)
    return Rule(f"HS{j}-Cmin{t}", k=1, m=t - 1, voters=(j,))


def hs_cmax(t: int, j: int = 0) -> Rule:
    """HS (worker ``j``) with maximum cycle duration ``t``."""
    _check_cycle(t)
    return Rule(f"HS{j}-Cmax{t}", k=1, big_m=t - 1, voters=(j,))


def _check_cycle(t: int) -> None:
    if t < 2:
        raise ValueError("cycle duration must be >= 2")
