"""Prompt templates (prompts/*.yaml), agent observations and rendering (Phase 1.4).

The neutral system prompt states the mechanism only: actions, aggregation rule, what a
round does, how issues affect output, how often issues arise, how the project
ends, and what the agent sees. It never states a score, an objective, team
welfare, optimal play, or computed values (DECISIONS D-007, D-013).
The separate goal treatments append one objective sentence (D-019).

How precisely the mechanics are described is the template's "detail level"
(D-016): the main versions use everyday words ("middle"); en_v1_vague and
en_v1_precise are the comparison arms. A template may "extend" another one and
override only some of its sections.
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
    if "extends" in t:
        merged = dict(load_template(t.pop("extends")))
        merged.update(t)
        t = merged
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


def _output_table(t: dict, config: GameConfig, member: int) -> str:
    """Exact output by number of issues (precise detail level only)."""
    o = t["output_table"]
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
    values = dict(
        p_pct=pct(p),
        p_one_in=str(round(1 / p)) if p > 0 else "never",
        cont_pct=pct(config.delta),
        end_pct=pct(1 - config.delta),
        output_table=_output_table(t, config, member) if "output_table" in t else "",
    )
    mech = {k: v.format(**values) for k, v in t["mechanics"].items()}
    system = t["system"].format(
        n=config.n,
        rule_text=rule_text,
        output_rule=mech["output"],
        issue_rule=mech["issues"],
        horizon_rule=mech["horizon"],
        info_text=t["info"][info].format(memory=memory),
    ).strip()
    return system + "\n\n" + t["objective"] if "objective" in t else system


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
    """One member's view at the start of a round (plus two fields that are
    computed for analysis but not rendered)."""

    member: int
    period: int
    tau: int
    met_before: bool
    own_issues: int
    own_output_if_work: float  # kept for analysis; not shown to the agent (D-016)
    issues: tuple[int, ...] | None  # public only
    total_output: float  # kept for analysis; not shown to the agent (D-013)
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
        r["own_issues"].format(own_issues=obs.own_issues),
    ]
    if obs.issues is not None:
        lines.append(r["others_issues"].format(issue_list=_issue_list(r, obs.issues, obs.member)))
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
