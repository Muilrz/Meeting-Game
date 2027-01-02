"""Meeting Game: LLM multi-agent team coordination experiments."""

from .arrivals import ArrivalProcess, Independent, Joint, PerfectlyCorrelated
from .episode import EpisodeDraw, draw_episode
from .game import GameConfig, MeetingGame, Policy, RoundRecord, State, play_episode
from .productivity import Binary, Geometric, Linear, Productivity, Tabular, Threshold
from .rules import ALL, Rule, fi, hs, hs_cmax, hs_cmin, ksv, pc, pc_cmin, pp, pp_cmax

__version__ = "0.1.0"

__all__ = [
    "ALL",
    "ArrivalProcess",
    "Binary",
    "EpisodeDraw",
    "GameConfig",
    "Geometric",
    "Independent",
    "Joint",
    "Linear",
    "MeetingGame",
    "PerfectlyCorrelated",
    "Policy",
    "Productivity",
    "RoundRecord",
    "Rule",
    "State",
    "Tabular",
    "Threshold",
    "draw_episode",
    "fi",
    "hs",
    "hs_cmax",
    "hs_cmin",
    "ksv",
    "pc",
    "pc_cmin",
    "play_episode",
    "pp",
    "pp_cmax",
]
