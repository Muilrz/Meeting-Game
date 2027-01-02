"""Outcome metrics for logged episodes (Phase 1.3; formulas in
docs/phase1/metrics.md).

Two tables are built from the game logs:

* ``round_table``: one row per team-period, with the first-best judgement of
  whether a meeting was needed (``need``) and the team gain dW;
* ``agent_round_table``: one row per member-period, with each reference's
  individual gain dpi and team gain dW, ready for the Phase 2 logit.

``summarize`` turns them into the metrics, pooled or per episode (episodes are
the clusters for inference).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from .counterfactual import Reference
from .episode import EpisodeDraw
from .game import GameConfig, RoundRecord, play_episode

Episodes = Mapping[object, Sequence[RoundRecord]]


def round_table(episodes: Episodes, fb: Reference) -> pd.DataFrame:
    """Team-level rows. ``need`` = the first best coordinates in this state;
    ``eligible`` = tau >= 1 (coordination is allowed)."""
    rows = []
    for ep, records in episodes.items():
        for r in records:
            g = fb.gains(r.issues, r.tau)
            rows.append(
                {
                    "episode": ep,
                    "period": r.period,
                    "tau": r.tau,
                    "eligible": r.tau >= 1,
                    "total_issues": int(r.issues.sum()),
                    "members_with_issue": int((r.issues > 0).sum()),
                    "n_votes_c": int(r.votes.sum()),
                    "n_members": len(r.votes),
                    "outcome_c": bool(r.outcome),
                    "welfare": r.welfare,
                    "arrivals": int(r.arrivals.sum()),
                    "need": r.tau >= 1 and fb.prescribes_coordination(r.issues, r.tau),
                    "dW_fb": g.dw,
                    "truncated": g.truncated,
                }
            )
    return pd.DataFrame(rows)


def agent_round_table(
    episodes: Episodes, references: Sequence[Reference]
) -> pd.DataFrame:
    """Member-level rows with dpi / dW under every reference (columns
    ``dpi_<name>``, ``dW_<name>``)."""
    rows = []
    for ep, records in episodes.items():
        for r in records:
            gains = {ref.name: ref.gains(r.issues, r.tau) for ref in references}
            for i in range(len(r.votes)):
                row = {
                    "episode": ep,
                    "period": r.period,
                    "member": i,
                    "tau": r.tau,
                    "eligible": r.tau >= 1,
                    "own_issues": int(r.issues[i]),
                    "others_issues": int(r.issues.sum() - r.issues[i]),
                    "vote_c": bool(r.votes[i]),
                    "outcome_c": bool(r.outcome),
                    "payoff": float(r.payoffs[i]),
                }
                for name, g in gains.items():
                    row[f"dpi_{name}"] = float(g.dpi[i])
                    row[f"dW_{name}"] = g.dw
                rows.append(row)
    return pd.DataFrame(rows)


def _ratio(num: float, den: float) -> float:
    return float(num) / float(den) if den else float("nan")


def summarize(rounds: pd.DataFrame) -> dict:
    """Pooled metrics from a ``round_table`` (see docs/phase1/metrics.md)."""
    el = rounds[rounds.eligible]
    c = rounds[rounds.outcome_c]
    votes_c = el.n_votes_c.sum()
    initiated = el[el.n_votes_c > 0]
    needed = el[el.need]
    cleared = c.total_issues.sum()
    return {
        "periods": len(rounds),
        "episodes": rounds.episode.nunique(),
        "individual_coord_rate": _ratio(votes_c, (el.n_members).sum()),
        "team_coord_rate": _ratio(len(c), len(rounds)),
        "vote_conversion": _ratio(el.loc[el.outcome_c, "n_votes_c"].sum(), votes_c),
        "initiation_success": _ratio(initiated.outcome_c.sum(), len(initiated)),
        "false_coord_rate": _ratio((~c.need).sum(), len(c)),
        "missed_coord_rate": _ratio((~needed.outcome_c).sum(), len(needed)),
        # severity: average team value lost per false / missed meeting (FB continuation)
        "false_coord_loss": float(-c.loc[~c.need, "dW_fb"].mean()) if (~c.need).any() else 0.0,
        "missed_coord_loss": (
            float(needed.loc[~needed.outcome_c, "dW_fb"].mean())
            if (~needed.outcome_c).any()
            else 0.0
        ),
        "need_rate": _ratio(len(needed), len(el)),
        "repair_precision": _ratio((c.total_issues > 0).sum(), len(c)),
        "repair_coverage": _ratio(cleared, rounds.arrivals.sum()),
        "mean_backlog": float(rounds.total_issues.mean()),
        "welfare_per_period": _ratio(rounds.welfare.sum(), len(rounds)),
        "welfare_per_episode": float(rounds.groupby("episode").welfare.sum().mean()),
        "truncated_share": float(rounds.truncated.mean()),
    }


def summarize_by_episode(rounds: pd.DataFrame) -> pd.DataFrame:
    """One row of metrics per episode (the clusters for inference)."""
    return pd.DataFrame(
        [{"episode": ep, **summarize(g)} for ep, g in rounds.groupby("episode", sort=False)]
    ).drop(columns="episodes")


def paired_welfare(
    config: GameConfig, draws: Sequence[EpisodeDraw], reference: Reference
) -> np.ndarray:
    """Total welfare of each episode when the reference policy is played on the
    same pre-drawn shocks (common random numbers). For the FB reference, use a
    worker-driven ``config.rule``: FB votes are unanimous."""
    policy = reference.policy()
    return np.array(
        [sum(r.welfare for r in play_episode(config, d, policy)) for d in draws]
    )
