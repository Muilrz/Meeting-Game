import json
from pathlib import Path

import pytest
import yaml

from meeting_game.posthoc import screen_episode
from meeting_game.prompting import render_system
from meeting_game.runner import EnvParams, specs_from_config


@pytest.mark.parametrize("name", ["or4ai_pilot", "or4ai_formal_public"])
def test_pilot_goals_rules_and_pairs(name):
    path = Path(__file__).parents[1] / "configs" / f"{name}.yaml"
    specs = specs_from_config(yaml.safe_load(path.read_text(encoding="utf-8")))
    assert len(specs) == len({s.episode_path(0) for s in specs}) == 9
    assert len({s.base_seed for s in specs}) == 1
    for spec in specs:
        cfg = spec.env.config(spec.rule)
        base = render_system("en_v1", cfg, "public", 10)
        treatment = render_system(spec.prompt_version, cfg, "public", 10)
        assert treatment.startswith(base)
        if spec.prompt_version == "en_v1_self":
            assert "your own cumulative output" in treatment[len(base):]
        elif spec.prompt_version == "en_v1_team":
            assert "sum of all four" in treatment[len(base):]
        else:
            assert treatment == base and "objective" not in base
    k2 = EnvParams().config("K2")
    assert "at least 2 of the 4" in render_system("en_v1", k2, "public", 10)
    assert not k2.rule.coordinate([True, False, False, False], 1)
    assert k2.rule.coordinate([True, False, False, True], 1)
    assert not k2.rule.coordinate([True] * 4, 0)


def make_episode(tmp_path, choices):
    rows = [{"type": "episode_start", "spec": {"run_id": "test", "rule": "PC",
             "info": "private", "prompt_version": "en_v1", "model": "test", "effort": "low"},
             "length": len(choices), "episode": 7, "system_prompts": ["my rules", "hidden rules"]}]
    for p, (x, action, valid) in enumerate(choices, 1):
        rows.append({"type": "call", "call_id": f"test/{p}", "member": 0, "period": p,
                     "issues": [x, 888], "tau": p, "model": "test", "action_valid": valid,
                     "parse_ok": valid, "action": action, "user_prompt": f"visible {p}",
                     "rationale": "hidden reason"})
        rows.append({"type": "round", "outcome": "hidden outcome"})
    rows.append({"type": "episode_end", "periods": len(choices)})
    path = tmp_path / "episode.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_posthoc_control_privacy_sampling_and_isolation(tmp_path):
    path = make_episode(tmp_path, [(1, "PRODUCE", True), (2, "PRODUCE", True),
                        (2, "COORDINATE", True), (0, "COORDINATE", True),
                        (0, "PRODUCE", True), (4, "PRODUCE", False)])
    original = path.read_bytes()
    audit, jobs = screen_episode(path)
    assert audit["A1"] == audit["A2"] == audit["B"] == audit["excluded"] == 1
    assert [m["label"] for m, _ in jobs] == ["A2", "A2_control", "B", "B_control"]
    for meta, req in jobs:
        assert "hidden" not in req.input and "888" not in req.input
        assert json.loads(req.input)["record"] == {
            "original_instructions": "my rules", "observation": f"visible {meta['period']}",
            "recorded_vote": meta["vote"],
        }
        assert req.call_id == "posthoc_v1/" + meta["call_id"]
    assert screen_episode(path) == (audit, jobs)
    assert path.read_bytes() == original


def test_posthoc_fallback_no_case_and_incomplete(tmp_path):
    path = make_episode(tmp_path, [(1, "PRODUCE", True)])
    audit, jobs = screen_episode(path)
    assert audit["sampled_A1"] == 1 and len(jobs) == 1 and audit["controls"] == 0
    path = make_episode(tmp_path, [(0, "PRODUCE", True)])
    assert screen_episode(path)[1] == []
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        screen_episode(path)
