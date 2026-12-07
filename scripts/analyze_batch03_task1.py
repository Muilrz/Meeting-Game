"""Phase 1 Task 1 analysis of the 03 batch, with seed-paired inference.

Run with PYTHONPATH=src. --blind-rationales prints a stratified sample of
rationales without action, condition or issue labels for qualitative coding.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from meeting_game.runner import load_episode


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/phase1_6_batch03_luna_en_v1"
TABLES = ROOT / "results/tables"
CELLS = ("PC-private", "PC-public", "PP-private", "PP-public")
CONTRASTS = {
    "PP_minus_PC_avg_over_info": (-.5, -.5, .5, .5),
    "public_minus_private_avg_over_rule": (-.5, .5, -.5, .5),
    "public_minus_private_PC": (-1, 1, 0, 0),
    "public_minus_private_PP": (0, 0, -1, 1),
    "interaction_PP_minus_PC_effect_of_public": (1, -1, -1, 1),
}
ISSUE_CONTEXTS = (
    "own_clear_others_clear", "own_clear_others_issue",
    "own_issue_others_clear", "own_issue_others_issue",
)
SAMPLED_CONTEXTS = ("own_clear_others_issue", "own_issue_others_clear")


def issue_context(call):
    own = call["issues"][call["member"]]
    others = sum(call["issues"]) - own
    return (
        f"own_{'issue' if own else 'clear'}"
        f"_others_{'issue' if others else 'clear'}"
    )


def read_counts():
    # Shape: condition, paired seed, number of C votes.
    votes = np.zeros((4, 30, 5), dtype=int)
    eligible = np.zeros((4, 30), dtype=int)
    output = np.zeros((4, 30))
    # Shape: condition, paired seed, observed issue context, [C votes, all votes].
    contexts = np.zeros((4, 30, len(ISSUE_CONTEXTS), 2), dtype=int)
    sample_pool = defaultdict(list)
    common_paths = {}
    for c, cell in enumerate(CELLS):
        paths = sorted((RAW / cell / "en_v1").glob("ep*.jsonl"))
        if len(paths) != 30:
            raise ValueError(f"Expected 30 completed episodes for {cell}")
        for e, path in enumerate(paths):
            start, rounds, calls = load_episode(path)
            path_key = (tuple(start["seed"]), start["length"])
            if (start["episode"] != e or len(rounds) != start["length"]
                    or common_paths.setdefault(e, path_key) != path_key):
                raise ValueError(f"Invalid paired episode: {path}")
            actual_k = 1 if c < 2 else 4
            for r in rounds:
                called = r.tau >= 1
                count = int(r.votes.sum())
                if r.outcome != (called and count >= actual_k) or (count and not called):
                    raise ValueError(f"Vote/outcome mismatch: {path}, round {r.period}")
                votes[c, e, count] += 1
                eligible[c, e] += int(called)
                output[c, e] += r.welfare
            if len(calls) != 4 * eligible[c, e]:
                raise ValueError(f"Missing or duplicate agent decisions: {path}")
            for call in calls:
                context = issue_context(call)
                coord = int(call["action"] == "COORDINATE")
                contexts[c, e, ISSUE_CONTEXTS.index(context)] += (coord, 1)
                if call["action_valid"] and context in SAMPLED_CONTEXTS:
                    sample_pool[cell, context, call["action"]].append((e, call))
    return votes, eligible, output, contexts, sample_pool


def blind_sample(pool):
    rng = np.random.default_rng(20261206)
    sample = []
    for stratum, calls in sorted(pool.items()):
        indices = rng.permutation(len(calls))
        distinct = set()
        for index in indices:
            episode, call = calls[index]
            if episode in distinct:
                continue
            sample.append((stratum, call))
            distinct.add(episode)
            if len(distinct) == 3:
                break
        if len(distinct) < 3:
            raise ValueError(f"Insufficient distinct episodes in stratum {stratum}")
    rng.shuffle(sample)
    return {
        f"R{i:02d}": {
            "condition": stratum[0],
            "issue_context": stratum[1],
            "action": stratum[2],
            "call_id": call["call_id"],
            "rationale": call["rationale"],
        }
        for i, (stratum, call) in enumerate(sample, 1)
    }


def ratio_by_cell(numerator, denominator, draws):
    point = numerator.sum(axis=1) / denominator.sum(axis=1)
    sample = numerator[:, draws].sum(axis=2) / denominator[:, draws].sum(axis=2)
    return point, sample


def effect(point, resampled):
    lo, hi = np.quantile(resampled, (.025, .975))
    return {"estimate": float(point), "bootstrap_95_ci": [float(lo), float(hi)]}


def paired_results(votes, eligible, output, contexts):
    draws = np.random.default_rng(20261205).integers(0, 30, (20_000, 30))
    rounds = votes.sum(axis=2)
    c_votes = votes @ np.arange(5)
    meetings = np.vstack((votes[:2, :, 1:].sum(axis=2), votes[2:, :, 4]))
    converted = np.vstack((c_votes[:2], 4 * votes[2:, :, 4]))
    metrics = {
        "individual_coordination_rate": (c_votes, 4 * eligible),
        "team_meeting_rate": (meetings, rounds),
        "vote_conversion_rate": (converted, c_votes),
        "output_per_round": (output, rounds),
    }
    factorial = {}
    for name, (num, den) in metrics.items():
        point, samples = ratio_by_cell(num, den, draws)
        factorial[name] = {
            "cells": {cell: effect(point[i], samples[i]) for i, cell in enumerate(CELLS)},
            "contrasts": {
                label: effect(np.asarray(weights) @ point, np.asarray(weights) @ samples)
                for label, weights in CONTRASTS.items()
            },
        }

    # Same votes and original state history, one-round counterfactual. Rates
    # use all rounds, including forced production (zero votes).
    pc_count = votes[:, :, 1:].sum(axis=2)
    pp_count = votes[:, :, 4]
    pc_point, pc_draw = ratio_by_cell(pc_count, rounds, draws)
    pp_point, pp_draw = ratio_by_cell(pp_count, rounds, draws)
    reclassification = {}
    for info, i, j in (("private", 0, 2), ("public", 1, 3)):
        observed_gap = pc_point[i] - pp_point[j]
        fixed_vote_gate_gap = ((pc_point[i] - pp_point[i]) + (pc_point[j] - pp_point[j])) / 2
        fixed_gate_vote_and_state_gap = ((pc_point[i] - pc_point[j]) + (pp_point[i] - pp_point[j])) / 2
        np.testing.assert_allclose(observed_gap, fixed_vote_gate_gap + fixed_gate_vote_and_state_gap)
        fixed_vote_gate_draw = ((pc_draw[i] - pp_draw[i]) + (pc_draw[j] - pp_draw[j])) / 2
        fixed_gate_history_draw = ((pc_draw[i] - pc_draw[j]) + (pp_draw[i] - pp_draw[j])) / 2
        reclassification[info] = {
            "observed_PC_minus_PP": effect(observed_gap, pc_draw[i] - pp_draw[j]),
            "same_votes_threshold_component": effect(fixed_vote_gate_gap, fixed_vote_gate_draw),
            "same_threshold_vote_and_state_history_component": effect(fixed_gate_vote_and_state_gap, fixed_gate_history_draw),
        }
    rule_replay = {
        cell: {
            "eligible_round_vote_counts_0_to_4":
                [int(eligible[i].sum() - pc_count[i].sum()), *votes[i, :, 1:].sum(axis=0).tolist()],
            "meetings_if_PC_holding_votes_fixed": int(pc_count[i].sum()),
            "meetings_if_PP_holding_votes_fixed": int(pp_count[i].sum()),
            "meeting_rate_if_PC_holding_votes_fixed": effect(pc_point[i], pc_draw[i]),
            "meeting_rate_if_PP_holding_votes_fixed": effect(pp_point[i], pp_draw[i]),
        }
        for i, cell in enumerate(CELLS)
    }

    vote_patterns = {}
    for j, context in enumerate(ISSUE_CONTEXTS):
        num, den = contexts[:, :, j, 0], contexts[:, :, j, 1]
        point, samples = ratio_by_cell(num, den, draws)
        vote_patterns[context] = {
            "cells": {
                cell: {"n": int(den[i].sum()), "votes_C": int(num[i].sum()), **effect(point[i], samples[i])}
                for i, cell in enumerate(CELLS)
            },
            "public_minus_private": {
                "PC": effect(point[1] - point[0], samples[1] - samples[0]),
                "PP": effect(point[3] - point[2], samples[3] - samples[2]),
            },
        }
    return factorial, rule_replay, reclassification, vote_patterns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blind-rationales", action="store_true")
    args = parser.parse_args()
    votes, eligible, output, contexts, pool = read_counts()
    if args.blind_rationales:
        for sample_id, row in blind_sample(pool).items():
            print(sample_id, row["rationale"])
        return
    factorial, replay, decomposition, patterns = paired_results(votes, eligible, output, contexts)
    payload = {
        "run_id": RAW.name,
        "episodes": 120,
        "paired_seeds": 30,
        "team_rounds": int(votes.sum()),
        "agent_decisions": int(contexts[..., 1].sum()),
        "factorial_results": factorial,
        "fixed_vote_rule_reclassification": replay,
        "PC_minus_PP_meeting_rate_decomposition": decomposition,
        "conditional_observed_vote_patterns": patterns,
        "method": [
            "Pooled ratios within each cell. Equal averaging over the two levels of the other factor for main effects.",
            "20,000 joint bootstrap resamples of the 30 paired seeds. Percentile intervals are exploratory and unadjusted.",
            "Fixed-vote reclassification preserves realized state paths and ballots. The threshold component is the average reclassification gap across histories from both rules. The remainder combines differences in realized voting and states.",
            "Issue-context differences are descriptive because issue states are affected by prior treatment and actions.",
        ],
    }
    (TABLES / "batch03_task1.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
