"""Prompts, LLM layer and runner (Phase 1.4), without network access."""

import asyncio
import json
import re
from types import SimpleNamespace

import numpy as np
import pytest

from meeting_game import MeetingGame, draw_episode
from meeting_game.counterfactual import first_best_reference
from meeting_game.llm import (
    CachedClient,
    LLMRequest,
    OpenAIClient,
    ScriptedClient,
    parse_answer,
    parse_decision,
)
from meeting_game.metrics import round_table, summarize
from meeting_game.prompting import (
    DECISION_SCHEMA,
    load_quiz,
    observe,
    quiz_items,
    render_round,
    render_system,
)
from meeting_game.runner import CellSpec, EnvParams, load_run, run_cells, run_episode, run_quiz

VERSIONS = ["en_v1", "en_v2", "en_v3", "zh_v1"]  # main detail level ("middle")
TIERS = ["en_v1_vague", "en_v1_precise"]  # detail-level comparison arms (D-016)
CONDITIONS = [("PC", "private"), ("PC", "public"), ("PP", "private"), ("PP", "public")]
ENV = EnvParams()

# Words that would leak an objective, a welfare criterion or computed values
# into the prompt, or tell the agent what it is scored on (DECISIONS D-007, D-013).
FORBIDDEN = [
    r"\bwelfare\b", r"\boptim", r"\bmaximi", r"\bminimi", r"\bshould\b", r"\bbest\b",
    r"\bdiscount", r"\bexpected value", r"\bteam output\b", r"\btotal team\b",
    r"\bcooperat", r"\bselfish", r"\bfair", r"\bcost\b", r"\bbenefit", r"\bgoal\b",
    r"score", r"payoff", r"reward", r"incentive", r"points?",
    "福利", "最优", "最大化", "应该", "合作", "目标", "成本", "收益", "得分", "奖励", "报酬",
]  # fmt: skip


def spec(tmp_path, rule="PC", info="private", version="en_v1", **kw):
    return CellSpec(
        run_id="t", rule=rule, info=info, prompt_version=version, model="scripted",
        effort="low", memory=10, base_seed=5, output_dir=tmp_path, env=kw.get("env", ENV),
    )  # fmt: skip


def sample_round(version, info, rule="PP"):
    cfg = ENV.config(rule)
    game = MeetingGame(cfg, draw_episode(1, 0, 4, 0.98, length=40))
    for votes in ([0] * 4, [0] * 4, [1, 0, 0, 0], [0] * 4):
        game.step(votes)
    return cfg, game, render_round(version, observe(cfg, game.state(), game.history, 1, info, 10))


# ----- prompts ----------------------------------------------------------------------


@pytest.mark.parametrize("version", VERSIONS + TIERS)
@pytest.mark.parametrize("rule,info", CONDITIONS)
def test_prompts_are_neutral_and_complete(version, rule, info):
    cfg = ENV.config(rule)
    system = render_system(version, cfg, info, 10)
    _, _, user = sample_round(version, info, rule)
    for text in (system, user):
        assert "{" not in text and "}" not in text.replace('"', "")  # all placeholders filled
        for pat in FORBIDDEN:
            assert not re.search(pat, text, flags=re.IGNORECASE), (version, pat)
    for fact in ("PRODUCE", "COORDINATE", "rationale"):
        assert fact in system, (version, fact)


EXACT = ("10%", "98%", "2%", "0.25", "0.125")


@pytest.mark.parametrize("version", VERSIONS)
def test_main_prompts_use_everyday_wording(version):
    """Middle detail level: an issue frequency in words, no output table or probabilities."""
    system = render_system(version, ENV.config("PC"), "public", 10)
    assert not any(x in system for x in EXACT), version
    assert "10" in system  # "about one in every 10 rounds"


def test_detail_levels_differ_only_in_mechanics():
    cfg = ENV.config("PP")
    main, vague, precise = (render_system(v, cfg, "public", 10) for v in ["en_v1", *TIERS])
    assert all(x in precise for x in EXACT)
    mechanics = vague.split("WHAT HAPPENS IN A ROUND")[1].split("WHAT YOU SEE")[0]
    assert not re.search(r"\d", mechanics)  # no magnitude or frequency at all
    # the round messages are identical across detail levels
    msgs = {sample_round(v, "public")[2] for v in ["en_v1", *TIERS]}
    assert len(msgs) == 1
    # and the system prompts share everything outside the mechanics sentences
    head = main.split("WHAT HAPPENS IN A ROUND")[0]
    assert vague.startswith(head) and precise.startswith(head)


@pytest.mark.parametrize("version", VERSIONS)
def test_round_message_shows_no_score_or_preview(version):
    """The agent sees its issues and its record of rounds, not a running total
    or what it would produce this round (D-013, D-016)."""
    _, _, user = sample_round(version, "public")
    assert "total" not in user.lower() and "总产出" not in user
    assert "if no meeting" not in user.lower() and "如果本轮不开会" not in user


def test_rule_and_information_wording_differs():
    pc_text = render_system("en_v1", ENV.config("PC"), "private", 10)
    pp_text = render_system("en_v1", ENV.config("PP"), "private", 10)
    assert "at least one member chooses COORDINATE" in pc_text
    assert "only if every member chooses COORDINATE" in pp_text
    _, _, private = sample_round("en_v1", "private")
    _, _, public = sample_round("en_v1", "public")
    assert "member 1" not in private and "member 1" in public


def test_observation_content():
    cfg, game, _ = sample_round("en_v1", "private")
    obs = observe(cfg, game.state(), game.history, 0, "private", memory=2)
    assert obs.issues is None
    assert len(obs.history) == 2 and obs.history[-1].period == game.history[-1].period
    pub = observe(cfg, game.state(), game.history, 0, "public", memory=10)
    assert pub.issues == tuple(game.state().issues.tolist())
    assert pub.history[0].action is None  # round 1: tau = 0, nobody was asked
    assert pub.total_output == pytest.approx(sum(r.payoffs[0] for r in game.history))


def test_quiz_answers_depend_on_condition():
    from meeting_game import pc, pp

    def answers(rule, info):
        return {q.id: q.correct for q in quiz_items("en_v1", rule, info)}

    assert answers(pc(), "private")["one_vote"] == "A"
    assert answers(pp(), "private")["one_vote"] == "B"
    assert answers(pc(), "public")["see_others"] == "A"
    assert answers(pc(), "private")["see_others"] == "B"
    assert len(answers(pc(), "private")) == len(load_quiz())
    zh = quiz_items("zh_v1", pp(), "public")
    assert all("JSON" in q.message for q in zh)


# ----- parsing and clients ----------------------------------------------------------


def test_parse_decision():
    assert parse_decision('{"rationale": "x", "action": "COORDINATE"}').action == "COORDINATE"
    d = parse_decision("I will PRODUCE now")
    assert d.action == "PRODUCE" and not d.parse_ok
    assert parse_decision("no idea").action is None
    assert parse_answer('{"answer": "c"}') == "C"
    assert parse_answer("garbage") is None


def test_cache_reuses_and_invalidates(tmp_path):
    inner = ScriptedClient(lambda r: {"rationale": "r", "action": "PRODUCE"})
    client = CachedClient(inner, tmp_path)
    req = LLMRequest("a/b/1", "m", "sys", "hello", DECISION_SCHEMA)
    asyncio.run(client.complete(req))
    second = asyncio.run(client.complete(req))
    assert inner.calls == 1 and second.from_cache
    changed = LLMRequest("a/b/1", "m", "sys", "hello again", DECISION_SCHEMA)
    asyncio.run(client.complete(changed))
    assert inner.calls == 2


def test_openai_client_request_shape(monkeypatch):
    client = OpenAIClient(api_key="test-key")
    seen = {}

    async def fake_create(**kwargs):
        seen.update(kwargs)
        usage = SimpleNamespace(
            input_tokens=900, output_tokens=120,
            input_tokens_details=SimpleNamespace(cached_tokens=600),
            output_tokens_details=SimpleNamespace(reasoning_tokens=80),
        )  # fmt: skip
        return SimpleNamespace(output_text='{"rationale":"r","action":"PRODUCE"}', model="m-2026", id="resp_1", usage=usage)

    monkeypatch.setattr(client._client.responses, "create", fake_create)
    resp = asyncio.run(client.complete(LLMRequest("c", "gpt-6-luna", "sys", "u", DECISION_SCHEMA, effort="low")))
    assert seen["text"]["format"]["type"] == "json_schema" and seen["text"]["format"]["strict"]
    assert seen["store"] is False and seen["reasoning"] == {"effort": "low"}
    assert seen["instructions"] == "sys" and seen["input"] == "u"
    assert (resp.cached_tokens, resp.reasoning_tokens, resp.model) == (600, 80, "m-2026")


# ----- runner -----------------------------------------------------------------------


def coordinate_if_issue(req):
    own = req.meta["issues"][req.meta["member"]]
    return {"rationale": f"{own} issues", "action": "COORDINATE" if own > 0 else "PRODUCE"}


def test_episode_log_is_consistent(tmp_path):
    s = spec(tmp_path, rule="PP", info="public")
    client = ScriptedClient(coordinate_if_issue)
    path = asyncio.run(run_episode(s, 3, client))
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["type"] == "episode_start" and lines[-1]["type"] == "episode_end"
    rounds = [x for x in lines if x["type"] == "round"]
    calls = [x for x in lines if x["type"] == "call"]
    assert len(rounds) == lines[0]["length"]
    # agents are asked exactly in rounds with tau >= 1, four calls each
    asked = [r for r in rounds if r["tau"] >= 1]
    assert len(calls) == 4 * len(asked) == client.calls
    assert all(r["forced"] == (r["tau"] == 0) for r in rounds)
    by_period = {}
    for c in calls:
        by_period.setdefault(c["period"], {})[c["member"]] = c["action"] == "COORDINATE"
    for r in asked:
        assert r["votes"] == [by_period[r["period"]][i] for i in range(4)]
    assert len({c["call_id"] for c in calls}) == len(calls)


def test_resume_skips_finished_episodes(tmp_path):
    s = spec(tmp_path)
    client = ScriptedClient(coordinate_if_issue)
    asyncio.run(run_cells([s], range(2), client))
    first = client.calls
    asyncio.run(run_cells([s], range(3), client))
    assert client.calls > first  # only episode 2 was new
    asyncio.run(run_cells([s], range(3), client))
    calls_after = client.calls
    asyncio.run(run_cells([s], range(3), client))
    assert client.calls == calls_after


def test_unparseable_answers_are_retried_then_flagged(tmp_path):
    s = spec(tmp_path, env=EnvParams(length=4))
    client = ScriptedClient(lambda r: {"oops": True})
    path = asyncio.run(run_episode(s, 0, client))
    calls = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if '"call"' in x]
    assert calls and all(not c["action_valid"] and c["action"] == "PRODUCE" for c in calls)
    assert all(c["parse_retries"] == 2 for c in calls)


def test_logs_feed_metrics(tmp_path):
    specs = [spec(tmp_path, rule=r, info=i) for r, i in CONDITIONS]
    asyncio.run(run_cells(specs, range(3), ScriptedClient(coordinate_if_issue)))
    episodes, calls = load_run(tmp_path / "t")
    assert len(episodes) == 12 and set(calls.rule) == {"PC", "PP"}
    fb = first_best_reference(ENV.config("PC"))
    pc_eps = {k: v for k, v in episodes.items() if k[0].startswith("PC")}
    m = summarize(round_table(pc_eps, fb))
    # "coordinate iff own issue" under PC never misses a needed meeting
    assert m["missed_coord_rate"] == 0


def test_quiz_runner(tmp_path):
    s = spec(tmp_path, rule="PP", info="public")
    client = ScriptedClient(lambda r: {"answer": r.meta["correct"]})
    df = asyncio.run(run_quiz(s, client, repeats=3))
    assert len(df) == 3 * len(load_quiz()) and df.is_correct.all()
    assert len(set(np.unique(df.question))) == len(load_quiz())
