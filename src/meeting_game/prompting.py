"""Prompt templates (prompts/*.yaml), agent observations and rendering (Phase 1.4).

The system prompt states the mechanism only: actions, aggregation rule, what a
round does, issue probability, productivity, continuation probability, what
the agent sees, and that its score is its own output. It never states an
objective to maximize, team welfare, optimal play, or computed values
(DECISIONS D-007, D-013).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import yaml

from .game import GameConfig, RoundRecord, State
from .productivity import Geometric
from .rules import ALL, Rule

Info = Literal["private", "public"]
PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"
ACTIONS = ("PRODUCE", "COORDINATE")

# JSON schema for structured outputs: rationale first, then the action.
DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "rationale": {"type": "string"},
        "action": {"type": "string", "enum": list(ACTIONS)},
    },
    "required": ["rationale", "action"],
    "additionalProperties": False,
}
QUIZ_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string", "enum": ["A", "B", "C", "D"]}},
    "required": ["answer"],
    "additionalProperties": False,
}


# ----- templates --------------------------------------------------------------------


@lru_cache(maxsize=None)
def load_template(version: str) -> dict:
    path = PROMPT_DIR / f"{version}.yaml"
    with path.open(encoding="utf-8") as f:
        t = yaml.safe_load(f)
    if t.get("version") != version:
        raise ValueError(f"{path} declares version {t.get('version')!r}")
    return t


@lru_cache(maxsize=None)
def load_quiz() -> list[dict]:
    with (PROMPT_DIR / "quiz.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)["questions"]


def num(x: float) -> str:
    """Compact number: 1, 0.5, 0.125, 23.63."""
    s = f"{x:.3f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def pct(p: float) -> str:
    return f"{100 * p:g}%"


def rule_key(rule: Rule) -> str:
    if rule.m != 1 or rule.big_m is not None or rule.voters is not None:
        raise NotImplementedError(f"no prompt wording for rule {rule.name}")
    if rule.k == 1:
        return "PC"
    if rule.k == ALL:
        return "PP"
    return "KSV"


def _output_text(t: dict, config: GameConfig, member: int) -> str:
    o = t["output"]
    f = lambda x: float(  # noqa: E731
        config.productivity(np.eye(config.n, dtype=int)[member] * x)[member]
    )
    prod = config.productivity
    last = 3 if isinstance(prod, Geometric) else 5
    parts = [o["intro"].format(v0=num(f(0)))]
    parts += [o["item"].format(x=x, fx=num(f(x))) for x in range(1, last + 1)]
    if isinstance(prod, Geometric):
        decay = np.broadcast_to(np.asarray(prod.decay, dtype=float), (config.n,))[member]
        parts.append(o["tail_geometric"].format(decay=num(decay)))
    else:
        parts.append(o["tail_generic"])
    return "".join(parts)


def render_system(
    version: str, config: GameConfig, info: Info, memory: int, member: int = 0
) -> str:
    """System prompt (rules of the game) for one member."""
    t = load_template(version)
    p = float(config.arrivals.marginal(config.n)[member])
    rule_text = t["rules"][rule_key(config.rule)].format(k=config.rule.k, n=config.n)
    return t["system"].format(
        n=config.n,
        rule_text=rule_text,
        output_text=_output_text(t, config, member),
        p_pct=pct(p),
        cont_pct=pct(config.delta),
        end_pct=pct(1 - config.delta),
        info_text=t["info"][info].format(memory=memory),
    ).strip()


# ----- observations -----------------------------------------------------------------


@dataclass(frozen=True)
class HistoryItem:
    period: int
    action: str | None  # None when the member was not asked (no meeting possible)
    meeting: bool
    output: float
    issues: tuple[int, ...] | None  # everyone's issues at the start (public only)


@dataclass(frozen=True)
class Observation:
    """Everything one member sees at the start of a round."""

    member: int
    period: int
    tau: int
    met_before: bool
    own_issues: int
    own_output_if_work: float
    issues: tuple[int, ...] | None  # public only
    total_output: float
    history: tuple[HistoryItem, ...]


def observe(
    config: GameConfig,
    state: State,
    history: Sequence[RoundRecord],
    member: int,
    info: Info,
    memory: int,
) -> Observation:
    """Build member ``member``'s view. Rounds with tau = 0 were not decided by
    the agents (no meeting possible), so they show no action."""
    public = info == "public"
    items = tuple(
        HistoryItem(
            period=r.period,
            action=None if r.tau == 0 else ACTIONS[int(r.votes[member])],
            meeting=bool(r.outcome),
            output=float(r.payoffs[member]),
            issues=tuple(int(v) for v in r.issues) if public else None,
        )
        for r in list(history)[-memory:]
    )
    return Observation(
        member=member,
        period=state.period,
        tau=state.tau,
        met_before=any(r.outcome for r in history),
        own_issues=int(state.issues[member]),
        own_output_if_work=float(config.productivity(state.issues)[member]),
        issues=tuple(int(v) for v in state.issues) if public else None,
        total_output=float(sum(r.payoffs[member] for r in history)),
        history=items,
    )


def _issue_list(r: dict, issues: Sequence[int], member: int) -> str:
    return ", ".join(
        r["member_you"].format(x=x) if j == member else r["member_other"].format(j=j + 1, x=x)
        for j, x in enumerate(issues)
    )


def render_round(version: str, obs: Observation) -> str:
    """User message for one member in one round."""
    r = load_template(version)["round"]
    since = r["since_meeting"] if obs.met_before else r["since_start"]
    lines = [
        r["header"].format(period=obs.period),
        since.format(tau=obs.tau),
        r["own_issues"].format(own_issues=obs.own_issues, own_output=num(obs.own_output_if_work)),
    ]
    if obs.issues is not None:
        lines.append(r["others_issues"].format(issue_list=_issue_list(r, obs.issues, obs.member)))
    lines.append(r["total"].format(total=num(obs.total_output)))
    if obs.history:
        lines.append(r["history_header"])
        for h in obs.history:
            row = r["history_row"].format(
                period=h.period,
                action=h.action if h.action is not None else r["history_no_choice"],
                meeting=r["meeting_yes"] if h.meeting else r["meeting_no"],
                output=num(h.output),
            )
            if h.issues is not None:
                row += r["history_row_issues"].format(
                    issue_list=_issue_list(r, h.issues, obs.member)
                )
            lines.append(row)
    else:
        lines.append(r["history_empty"])
    lines.append(r["ask"])
    return "\n".join(lines)


# ----- comprehension quiz -----------------------------------------------------------


@dataclass(frozen=True)
class QuizItem:
    id: str
    topic: str
    message: str
    correct: str


def quiz_items(version: str, rule: Rule, info: Info) -> list[QuizItem]:
    """Quiz questions rendered for a prompt version and condition."""
    t = load_template(version)
    lang = t["language"]
    key = rule_key(rule)
    items = []
    for q in load_quiz():
        text = q[lang]
        ans = q["answer"]
        correct = ans.get("any") or ans.get(key) or ans.get(info)
        if correct is None:
            continue
        opts = "\n".join(f"{k}. {v}" for k, v in text["options"].items())
        items.append(QuizItem(q["id"], q["topic"], f"{t['quiz_intro']}\n\n{text['text']}\n{opts}", correct))
    return items
