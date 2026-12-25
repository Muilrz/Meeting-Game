"""Check the exact 16-vote cohort and the data exposed to each probe."""
import asyncio
import json

import run_posthoc_pilot as pilot
from summarize import read_votes, summarize

from meeting_game.llm import ScriptedClient


def test_pilot_context_and_questions(tmp_path, monkeypatch):
    jobs = pilot.prepare()
    archive = {row["call_id"]: row for row in read_votes()}
    assert len(jobs) == 32
    assert len({r.call_id for _, r in jobs}) == 32
    assert len({m["call_id"] for m, _ in jobs}) == 16
    for (a, q1), (b, q2) in zip(jobs[:16], jobs[16:]):
        assert a["call_id"] == b["call_id"]
        assert a["qid"] == "Q1" and b["qid"] == "Q2"
        assert q1.model == q2.model == "gpt-6-luna"
        assert q1.effort == q2.effort == "low"
        assert q1.instructions == q2.instructions
        assert q1.fingerprint() != q2.fingerprint()
        source = pilot.ROOT / "data/raw" / (a["call_id"].rsplit("/", 2)[0] + ".jsonl")
        records = list(map(json.loads, source.read_text(encoding="utf-8").splitlines()))
        vote = next(r for r in records if r.get("call_id") == a["call_id"])
        saved = archive[a["call_id"]]
        assert (saved["action"], saved["rationale"]) == (vote["action"], vote["rationale"])
        assert (saved["pair"], saved["label"]) == (a["pair"], a["label"])
        for meta, req in [(a, q1), (b, q2)]:
            assert json.loads(req.input) == {
                "record": {"original_instructions": records[0]["system_prompts"][vote["member"]],
                           "observation": vote["user_prompt"], "recorded_vote": vote["action"]},
                "question": pilot.PROMPTS[meta["qid"]],
            }

    monkeypatch.setattr(pilot, "OUT", tmp_path)
    client = ScriptedClient(lambda r: {"answer": "test answer"})
    asyncio.run(pilot.run(jobs, client))
    assert client.calls == len((tmp_path / "responses.jsonl").read_text().splitlines()) == 32


def test_archived_values_and_counts():
    rows = read_votes()
    archive = {row["call_id"]: row for row in rows}
    checked = set()
    path = pilot.ROOT / "data/processed/batch03_task2_decisions.jsonl"
    with path.open(encoding="utf-8") as f:
        for record in map(json.loads, f):
            key = record["call_id"]
            if key not in archive:
                continue
            values = record["held_out_visible_information_values"]
            for model in ("EQ", "FB"):
                own = values[f"delta_pi_{model}"]
                assert archive[key]["values"][model] == [own, values[f"delta_W_{model}"] - own]
            assert archive[key]["pivotal"] == record["held_out_pivotal_frequency"]
            checked.add(key)
    assert checked == set(archive)
    result = summarize(rows)
    assert result["按问题"]["Q1"] == {"同": 9, "补": 5, "新": 1, "改": 1, "偏": 0}
    assert result["按问题"]["Q2"] == {"同": 4, "补": 9, "新": 0, "改": 2, "偏": 1}
    assert result["按选票"] == {"两问均为同或补": 12, "新": 1, "改或偏": 3}
    assert result["两种口径下均有收益冲突的组"] == [1, 3, 6, 7, 8]
