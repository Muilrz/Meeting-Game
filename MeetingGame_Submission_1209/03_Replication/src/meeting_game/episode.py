"""Pre-drawn randomness for one episode: its length and every period's shocks.

Random termination: period 1 always happens; after each period the game
continues with probability ``delta``. So P(L = k) = delta**(k-1) * (1 - delta)
and E[L] = 1 / (1 - delta). The expected undiscounted total payoff equals the
discounted value in R&C, so the stationary DP is the right benchmark.

The same ``EpisodeDraw`` is reused across conditions (common random numbers,
DECISIONS D-005).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class EpisodeDraw:
    """Length and per-period uniforms of one episode.

    ``uniforms[t]`` (length ``n + 1``) drives issue arrivals in period ``t + 1``,
    indexed by calendar period. The first ``n`` columns feed independent
    arrivals, the last column feeds perfectly correlated arrivals.
    """

    seed: tuple[int, int]
    length: int
    uniforms: np.ndarray

    @property
    def n(self) -> int:
        return self.uniforms.shape[1] - 1


def draw_episode(
    base_seed: int,
    episode_index: int,
    n: int,
    delta: float,
    length: int | None = None,
) -> EpisodeDraw:
    """Draw one episode reproducibly from ``(base_seed, episode_index)``.

    Args:
        base_seed: Namespace for a batch of episodes (pilot and formal runs use
            different values).
        episode_index: Index of the episode within the batch.
        n: Team size.
        delta: Per-period continuation probability.
        length: If given, use this length instead of a random one.
    """
    if not 0.0 < delta < 1.0:
        raise ValueError("delta must lie in (0, 1)")
    ss = np.random.SeedSequence([base_seed, episode_index])
    len_rng, shock_rng = (np.random.default_rng(s) for s in ss.spawn(2))
    if length is None:
        # numpy's geometric counts trials up to and including the first success,
        # where "success" = the game stops (probability 1 - delta).
        length = int(len_rng.geometric(1.0 - delta))
    elif length < 1:
        raise ValueError("length must be >= 1")
    uniforms = shock_rng.random((length, n + 1))
    return EpisodeDraw(seed=(base_seed, episode_index), length=length, uniforms=uniforms)
