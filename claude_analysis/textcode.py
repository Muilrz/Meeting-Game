"""Transparent keyword codebook for the rationales (Task 1, channel A).

Each theme is a case-insensitive regular expression applied to the rationale
text only (no action / rule / information / state is used), so the coding is
"text-only blind" by construction. The dictionary was written after reading a
stratified sample of 48 rationales (6 per cell x action); its precision for the
two flags that matter for data quality is checked by hand in task1_behavior.py.
"""

from __future__ import annotations

import re

import pandas as pd

THEMES: dict[str, str] = {
    # own state
    "own_issue": r"\b(my (one |two |three |four |\d+ )?(unresolved )?issues?\b|i have (an?|one|two|three|four|\d+) (unresolved )?issues?|my output (has |is )?(already )?(fallen|dropped|reduced|cut|halved|lower)|with (one|two|three|four|\d+) unresolved issues?)",
    "no_own_issue": r"(i have no (unresolved )?issues|no unresolved issues (of my own|on my (side|part))|my output is (at )?full|i have none|none of my own)",
    # consequences
    "repair_benefit": r"((clear|resolv|fix|reset)\w*[^.]{0,40}(issues?|backlog))|(restor\w*[^.]{0,30}(productivity|output))",
    "meeting_cost": r"((cost|lose|losing|sacrific|forgo|give up|wast)\w*[^.]{0,40}(round|output|work|production|progress))|(full|whole|entire) round",
    "team_frame": r"(\bteam\b|whole team|everyone|all members|other members|teammates?|members'|across the team|for all)",
    "accumulation_time": r"(rounds? (have )?passed|since the last meeting|accumulat|overdue|build(ing)? up|piling)",
    "tolerate_wait": r"(only one|just one|single issue|modest|small|minor|manageable|\blater\b|reconsider|wait|if (more )?issues (accumulate|build|grow))",
    # strategic reasoning about the vote
    "costless_vote": r"(costs? (me |us )?nothing|no cost|without cost|does not (prevent|stop)|doesn.t (prevent|stop)|(output|work) (is |remains )?unchanged|same output|no downside|nothing to lose|does not pause|would not pause|not sacrifice|sacrifice no)",
    "futility": r"(others? (have|has) not (joined|coordinated|chosen)|haven.t (joined|coordinated)|repeated(ly)?[^.]{0,40}not (yet )?(produced|led|resulted)|has not (yet )?(produced|led|resulted)|unsuccessful|not guaranteed|unlikely (to|that)[^.]{0,30}(meeting|coordinat|others|everyone|all)|(others|everyone) (are|is) unlikely|in vain|fail(ed|s)? to)",
    "free_ride": r"(unless (another|someone|a teammate|other members?|others?) (initiates?|calls?|requests?|chooses?|asks?)|let (others|someone else)|another member (can|could|will) (call|request|initiate))",
    "infer_others": r"(others? (may|might|could|likely|probably) (have|be)|issues may have accumulated|team (may|might|could|likely) (have|has)|even though i have none|teammates? (may|might))",
    "unanimity": r"(unanim|every member|all four|everyone (must|has to|needs to|agrees|also)|all members (must|choose|agree)|requires? (all|every))",
}

MISREAD = re.compile(
    r"((meeting|coordinat\w*|coordination)[^.]{0,40}(cannot be held|can.t be held|not possible|impossible|unavailable|barred|not allowed|not permitted|isn.t possible|not available)[^.]{0,40}(this round|now|in round \d+|immediately after|right after|just))"
    r"|((coordination|a meeting|meetings?) (is|are) (also )?(unavailable|barred|not allowed|not permitted|impossible))"
    r"|((cannot|can.t|could not) (be held|hold a meeting|trigger a meeting)[^.]{0,30}(this round|now|immediately|right after))",
    re.I,
)

IMPLIED_C = re.compile(
    r"(i.ll (coordinate|support a meeting|choose coordinate|request|ask for)|i (will|should|would) (coordinate|request|ask for|support)|"
    r"coordinating (is|now|keeps|preserves|seems|makes|gives|could|would|can)|choosing coordinate|requesting (a meeting|one)|"
    r"worth(while)?[^.]{0,30}(coordinat|meeting)|(call|request|ask for) a meeting (now|this round)|so i.ll coordinate|i choose coordinate)",
    re.I,
)
IMPLIED_P = re.compile(
    r"(keep (working|producing|produc)|continue (working|producing|to produce|to work)|i.ll (produce|work|keep)|i (will|should|would) (produce|work|keep|continue)|"
    r"producing (is|now|keeps|preserves|avoids|lets|maintains|makes|seems|remains|gives)|choose produce|stick with produc|working (is|now|this round|keeps|preserves))",
    re.I,
)

_COMPILED = {k: re.compile(v, re.I) for k, v in THEMES.items()}


def code(texts: pd.Series) -> pd.DataFrame:
    out = pd.DataFrame(index=texts.index)
    for k, rx in _COMPILED.items():
        out[k] = texts.str.contains(rx)
    out["misread_unavailable"] = texts.str.contains(MISREAD)
    c = texts.str.contains(IMPLIED_C)
    p = texts.str.contains(IMPLIED_P)
    out["implied"] = "unclear"
    out.loc[c & ~p, "implied"] = "COORDINATE"
    out.loc[p & ~c, "implied"] = "PRODUCE"
    return out
