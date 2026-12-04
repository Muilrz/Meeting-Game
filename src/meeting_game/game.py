"""The Meeting Game engine (Roels & Corbett 2024, Section 3).

Per period:
  1. state (x, tau) at the start of the period;
  2. every member states a preference a_i in {P, C};
  3. the rule aggregates them into the team outcome Y;
  4. Y = P: member i earns f_i(x_i), new issues arrive, x += xi, tau += 1;
     Y = C: everyone earns 0, no new issues, x = 0, tau = 0;
  5. the episode continues until its pre-drawn length is reached.

An episode starts at x = 0, tau = 0, as if a meeting had just happened.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np

from .arrivals import ArrivalProcess
from .episode import EpisodeDraw
from .productivity import Productivity
from .rules import Rule


@dataclass(frozen=True)
class GameConfig:
    """Everything that defines one experimental environment."""

    n: int
    rule: Rule
    productivity: Productivity
    arrivals: ArrivalProcess
    delta: float

    def __post_init__(self) -> None:
        if self.n < 1:
            raise ValueError("team size n must be >= 1")
        if not 0.0 < self.delta < 1.0:
            raise ValueError("delta must lie in (0, 1)")
        if self.rule.voters is not None and any(
            not 0 <= j < self.n for j in self.rule.voters
        ):
            raise ValueError("rule voters must be member indices in [0, n)")


@dataclass(frozen=True)
class State:
    """Start-of-period state."""

    period: int  # 1-based calendar period
    issues: np.ndarray  # x, shape (n,)
    tau: int  # periods since last coordination


@dataclass(frozen=True)
class RoundRecord:
    """What happened in one period. Votes and outcome use True for C."""

    period: int
    tau: int
    issues: np.ndarray
    votes: np.ndarray
    outcome: bool
    payoffs: np.ndarray
    arrivals: np.ndarray

    @property
    def welfare(self) -> float:
        return float(self.payoffs.sum())

    def as_dict(self) -> dict:
        return {
            "period": self.period,
            "tau": self.tau,
            "issues": self.issues.tolist(),
            "votes": self.votes.astype(bool).tolist(),
            "outcome": "C" if self.outcome else "P",
            "payoffs": self.payoffs.tolist(),
            "welfare": self.welfare,
            "arrivals": self.arrivals.tolist(),
        }


@dataclass
class MeetingGame:
    """One episode of the game, driven one period at a time."""

    config: GameConfig
    draw: EpisodeDraw
    _issues: np.ndarray = field(init=False, repr=False)
    _tau: int = field(init=False, default=0)
    _period: int = field(init=False, default=1)
    history: list[RoundRecord] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        if self.draw.n != self.config.n:
            raise ValueError("episode draw was made for a different team size")
        self._issues = np.zeros(self.config.n, dtype=int)

    @property
    def done(self) -> bool:
        return self._period > self.draw.length

    def state(self) -> State:
        return State(period=self._period, issues=self._issues.copy(), tau=self._tau)

    def step(self, votes: Sequence[bool]) -> RoundRecord:
        """Play one period with the members' stated preferences (True = C)."""
        if self.done:
            raise RuntimeError("episode is over")
        cfg = self.config
        votes_arr = np.asarray(votes, dtype=bool)
        if votes_arr.shape != (cfg.n,):
            raise ValueError(f"expected {cfg.n} votes, got shape {votes_arr.shape}")

        coordinate = cfg.rule.coordinate(votes_arr, self._tau)
        if coordinate:
            payoffs = np.zeros(cfg.n)
            arrivals = np.zeros(cfg.n, dtype=int)
        else:
            payoffs = cfg.productivity(self._issues)
            arrivals = cfg.arrivals.from_uniforms(self.draw.uniforms[self._period - 1], cfg.n)

        record = RoundRecord(
            period=self._period,
            tau=self._tau,
            issues=self._issues.copy(),
            votes=votes_arr.copy(),
            outcome=coordinate,
            payoffs=payoffs,
            arrivals=arrivals,
        )
        self.history.append(record)

        if coordinate:
            self._issues = np.zeros(cfg.n, dtype=int)
            self._tau = 0
        else:
            self._issues = self._issues + arrivals
            self._tau += 1
        self._period += 1
        return record


Policy = Callable[[State], Sequence[bool]]
"""Maps the start-of-period state to every member's vote (True = C)."""


def play_episode(config: GameConfig, draw: EpisodeDraw, policy: Policy) -> list[RoundRecord]:
    """Run a whole episode with a state-based policy (rational benchmarks,
    scripted agents, tests). LLM agents use ``MeetingGame`` directly."""
    game = MeetingGame(config, draw)
    while not game.done:
        game.step(policy(game.state()))
    return game.history
