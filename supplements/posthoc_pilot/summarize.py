"""Recount the archived pilot ratings without reading credentials or calling a model."""
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATINGS = ("同", "补", "新", "改", "偏")


def summarize(rows):
    pairs = defaultdict(list)
    ratings = {"Q1": Counter(), "Q2": Counter()}
    by_vote = Counter()
    for vote in rows:
        pairs[vote["pair"]].append(vote)
        codes = vote["rating1"], vote["rating2"]
        for question, code in zip(ratings, codes):
            if code not in RATINGS or not vote[question].strip():
                raise ValueError(f"Invalid rating or answer for {vote['call_id']}")
            ratings[question][code] += 1
        if {"改", "偏"}.intersection(codes):
            by_vote["改或偏"] += 1
        elif "新" in codes:
            by_vote["新"] += 1
        else:
            by_vote["两问均为同或补"] += 1

    if set(pairs) != set(range(1, 9)) or len({v["call_id"] for v in rows}) != 16:
        raise ValueError("Expected 8 pairs and 16 distinct votes")
    conflicts = []
    for number, pair in sorted(pairs.items()):
        if len(pair) != 2 or {v["action"] for v in pair} != {"PRODUCE", "COORDINATE"}:
            raise ValueError(f"Invalid pair {number}")
        if all(v["values"][model][0] * v["values"][model][1] < 0
               for v in pair for model in ("EQ", "FB")):
            conflicts.append(number)
    return {"按问题": {q: {c: counts[c] for c in RATINGS} for q, counts in ratings.items()},
            "按选票": dict(by_vote), "两种口径下均有收益冲突的组": conflicts}


def read_votes():
    return [json.loads(line) for line in (HERE / "votes.jsonl").read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    print(json.dumps(summarize(read_votes()), ensure_ascii=False, indent=2))
