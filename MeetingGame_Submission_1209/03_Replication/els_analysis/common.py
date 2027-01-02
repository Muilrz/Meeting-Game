"""Numerical primitives used by the voting and scheduling models."""
from functools import lru_cache
from meeting_game import rules as R
from meeting_game.arrivals import Independent
from meeting_game.counterfactual import first_best_reference
from meeting_game.game import GameConfig
from meeting_game.productivity import Geometric

N, V, DECAY, P, DELTA = 4, 1.0, 0.5, 0.1, 0.98
X_MAX = 6


def config(rule=None) -> GameConfig:
    return GameConfig(N, rule or R.pc(), Geometric(V, DECAY), Independent(P), DELTA)


@lru_cache(maxsize=1)
def fb_ref():
    return first_best_reference(config(), X_MAX)
