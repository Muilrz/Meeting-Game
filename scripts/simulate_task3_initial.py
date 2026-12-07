"""First Task 3 scheduling comparison using the two Task 2 voter models."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import yaml

from meeting_game import draw_episode
from analyze_batch03_task2 import (
    CELLS, ROOT, X_MAX, expit, feature_design, fit, fit_projections, projection_index,
    read_data, value_gaps,
)
from validate_batch03_task2 import fit_shared_weight, vote_pattern_probabilities


TUNE_NAMESPACE, EVAL_NAMESPACE = 32103, 32104
TUNE_EPISODES, EVAL_EPISODES = 360, 1000
MODELS = ("visible_state_baseline", "visible_information_FB_structure")
OUT = ROOT / "results/tables/task3_scheduling_initial.json"
METRICS = (
    "rounds", "output", "meetings", "need", "misses", "false_meetings",
    "issues", "public_vote_rounds", "switches", "pc_vote_rounds", "vote_rounds",
)


@dataclass(frozen=True)
class Schedule:
    name: str
    family: str
    public: bool = False
    fixed_pc: bool = False
    period: int = 0
    wait: int = 0
    affected: int = 0


def candidates():
    fixed = [
        Schedule(cell, "fixed_vote", public=bool(i % 2), fixed_pc=i < 2)
        for i, cell in enumerate(CELLS)
    ]
    intervals = [Schedule(f"FI-{t}", "fixed_interval", period=t) for t in range(2, 16)]
    timed = [
        Schedule(f"wait-{wait}-{'public' if public else 'private'}", "wait_switch",
                 public=public, wait=wait)
        for public in (False, True) for wait in (2, 3, 4, 6, 8, 12)
    ]
    state = [
        Schedule(f"affected-{affected}-wait-{wait}-public", "state_switch",
                 public=True, wait=wait, affected=affected)
        for affected in (1, 2, 3, 4) for wait in (4, 8, 12)
    ]
    return fixed + intervals + timed + state


@dataclass(frozen=True)
class Voters:
    model: str
    coefficients: np.ndarray
    shared_weight: np.ndarray
    projected_gaps: np.ndarray

    def probabilities(self, cell, issues, tau, fb):
        b = self.coefficients
        regime = cell[:, None]
        eta = np.broadcast_to(b[regime], issues.shape).copy()
        if self.model == MODELS[0]:
            eta += b[4+regime]*(issues>0) + b[8+regime]*(issues>=2)
            eta += b[12+regime]*np.log1p(tau[:, None])
            other_affected = (issues>0).sum(axis=1)[:, None]-(issues>0)
            visibility_coefficient = np.array([0, b[16], 0, b[17]])
            eta += visibility_coefficient[regime]*other_affected
        else:
            pi = fb
            welfare = fb.sum(axis=1)[:, None]
            private = cell % 2 == 0
            if private.any():
                p_issues = issues[private]
                key = projection_index(
                    cell[private, None], p_issues,
                    (p_issues>0).sum(axis=1)[:, None]-(p_issues>0), tau[private, None],
                )
                pi = fb.copy()
                pi[private] = self.projected_gaps[key, 0]
                welfare = np.broadcast_to(welfare, issues.shape).copy()
                welfare[private] = self.projected_gaps[key, 1]
            eta += b[4]*pi + b[5]*welfare
        return expit(eta)


def fit_voters(cfg, gap):
    rows, _ = read_data(cfg, gap)
    take = np.ones(len(rows), dtype=bool)
    proj = fit_projections(rows, take)
    designs, _, _ = feature_design(rows, proj)
    y = rows[:, 3].astype(bool)
    cell = rows[::4,0].astype(int)
    x = rows[:,4].astype(int).reshape(-1,4)
    output = {}
    for name in MODELS:
        b = fit(designs[name], y)
        p = expit(designs[name] @ b).reshape(-1,4)
        q_ind,q_shared = vote_pattern_probabilities(p, y.reshape(-1,4))
        weights = np.array([fit_shared_weight(q_ind[cell==i],q_shared[cell==i]) for i in range(4)])
        voters = Voters(name, b, weights, proj[1])
        # Check the rollout feature evaluator against the Task 2 design on raw states:
        # the fitted model inputs include issue context for all four members.
        raw = ROOT / cfg["output_dir"] / cfg["run_id"]
        from meeting_game.runner import load_episode
        logged_issues = []
        for label in CELLS:
            for e in range(cfg["episodes"]):
                _, _, calls = load_episode(raw / label / "en_v1" / f"ep{e:04}.jsonl")
                by_period = {}
                for call in calls:
                    by_period.setdefault(call["period"], []).append(call)
                logged_issues.extend(
                    group[0]["issues"] for group in by_period.values()
                    if len(group)==4 and all(c["action_valid"] for c in group)
                )
        logged_issues = np.minimum(np.asarray(logged_issues), X_MAX)
        assert np.array_equal(logged_issues,x)
        fbg = rows[:,8].reshape(-1,4)
        np.testing.assert_allclose(voters.probabilities(cell,logged_issues,rows[::4,6].astype(int),fbg),p)
        output[name] = voters
    return output


def environment_paths(cfg, namespace, episodes):
    env = cfg["env"]
    lengths = np.empty(episodes, dtype=int)
    draws = []
    for e in range(episodes):
        d = draw_episode(namespace,e,env["n"],env["delta"])
        lengths[e] = d.length
        draws.append(d.uniforms)
    arrivals = np.zeros((lengths.max(),episodes,4),dtype=bool)
    for i,uniform in enumerate(draws):
        arrivals[:lengths[i],i] = uniform[:,:4]<env["p"]
    votes_rng = np.random.default_rng(np.random.SeedSequence([namespace,17]))
    uniform = votes_rng.random((lengths.max(),episodes,6))
    return lengths, arrivals, uniform


def simulate(cfg, policies, voters, gap, paths):
    lengths, arrivals, streams = paths
    ns, ne = len(policies), len(lengths)
    x = np.zeros((ns,ne,4),dtype=int)
    tau = np.zeros((ns,ne),dtype=int)
    counts = np.zeros((ns,ne,len(METRICS)))
    previous_cell = np.full((ns,ne),-1)
    result_center = gap["FB"].sum(axis=-1)
    voter_policy = np.array([a.family in ("fixed_vote","wait_switch","state_switch") for a in policies])
    social = np.array([a.family=="first_best" for a in policies])
    period = np.array([a.period for a in policies])[:,None]
    waits = np.array([a.wait for a in policies])[:,None]
    affected = np.array([a.affected for a in policies])[:,None]
    public = np.array([a.public for a in policies])[:,None]
    always_pc = np.array([a.fixed_pc for a in policies])[:,None]
    for t in range(len(arrivals)):
        living = lengths>t
        current = x[:,living]
        elapsed = tau[:,living]
        active = elapsed>0
        issue_grid = tuple(np.minimum(current,X_MAX).transpose(2,0,1))
        meeting_needed = (result_center[issue_grid]>=0)&active
        meeting = (active & (period>0) & (elapsed>=period-1)) | (social[:,None] & meeting_needed)
        use_pc = always_pc | ((waits>0)&(elapsed>=waits))
        use_pc |= (affected>0)&((current>0).sum(axis=2)>=affected)
        current_cell = np.where(use_pc,0,2)+public
        can_vote = active & voter_policy[:,None]
        if can_vote.any():
            state = current[can_vote]
            grid = tuple(np.minimum(state,X_MAX).T)
            cells = current_cell[can_vote]
            p = voters.probabilities(cells,state,elapsed[can_vote],gap["FB"][grid])
            u = streams[t,living]
            round_rows = np.nonzero(can_vote)[1]
            draws = u[round_rows]
            shared = draws[:,5]<voters.shared_weight[cells]
            noise = np.where(shared[:,None],draws[:,4,None],draws[:,:4])
            chosen = (noise<p).sum(axis=1)
            meeting[can_vote] = chosen>=np.where(cells<2,1,4)
        env = cfg["env"]
        team_output = (env["v"]*env["decay"]**current).sum(axis=2)*(~meeting)
        before = previous_cell[:,living]
        switches = can_vote & (before>=0) & (before!=current_cell)
        counts[:,living] += np.stack([
            np.ones_like(elapsed), team_output, meeting, meeting_needed,
            meeting_needed&~meeting, meeting&~meeting_needed, current.sum(axis=2),
            can_vote&public, switches, can_vote&use_pc, can_vote,
        ],axis=2)
        previous_cell[:,living] = np.where(can_vote,current_cell,before)
        x[:,living] = np.where(meeting[...,None],0,current+arrivals[t,living])
        tau[:,living] = np.where(meeting,0,elapsed+1)
    return counts


def pooled(counts):
    rounds, output, meet, need, missed, false, issues, public, switches, pc, vote = counts.sum(axis=0)
    return {
        "team_output_per_round":output/rounds,
        "meetings_per_round":meet/rounds,
        "missed_coordination_rate":missed/need if need else None,
        "false_coordination_rate":false/meet if meet else None,
        "mean_backlog":issues/rounds,
        "public_vote_round_share":public/rounds,
        "rule_switches_per_round":switches/rounds,
        "PC_share_of_eligible_voting_rounds":pc/vote if vote else None,
    }


def paired_delta(a,b,resamples):
    x,y = a[resamples].sum(axis=1),b[resamples].sum(axis=1)
    interval = np.quantile(x[:,1]/x[:,0]-y[:,1]/y[:,0],[.025,.975])
    return {
        "point":float(pooled(a)["team_output_per_round"]-pooled(b)["team_output_per_round"]),
        "paired_seed_bootstrap_95_ci":interval.tolist(),
    }


def main():
    cfg = yaml.safe_load((ROOT/"configs/main_luna_en_v1.yaml").read_text(encoding="utf-8"))
    gap,_=value_gaps(**cfg["env"])
    voters=fit_voters(cfg,gap)
    trial=candidates()
    tune=environment_paths(cfg,TUNE_NAMESPACE,TUNE_EPISODES)
    tune_values={}
    for name in MODELS:
        v = simulate(cfg,trial,voters[name],gap,tune)
        tune_values[name] = np.array([pooled(a)["team_output_per_round"] for a in v])
        print("Tuned",name,flush=True)
    mean_value=np.stack(list(tune_values.values())).mean(axis=0)
    selectors = {
        "fixed_vote":lambda q:q.family=="fixed_vote",
        "fixed_interval":lambda q:q.family=="fixed_interval",
        "wait_private":lambda q:q.family=="wait_switch" and not q.public,
        "wait_public":lambda q:q.family=="wait_switch" and q.public,
        "state_switch":lambda q:q.family=="state_switch",
    }
    winner = {
        family: max((i for i,q in enumerate(trial) if accepts(q)),key=lambda i:mean_value[i])
        for family,accepts in selectors.items()
    }
    picked=list(range(4))+list(winner.values())[1:]
    benchmark=Schedule("first-best","first_best")
    eval_policies=[trial[i] for i in picked]+[benchmark]
    eval_paths=environment_paths(cfg,EVAL_NAMESPACE,EVAL_EPISODES)
    resamples=np.random.default_rng(32105).integers(0,EVAL_EPISODES,(5000,EVAL_EPISODES))
    winner_fixed=trial[winner["fixed_vote"]].name
    output={
        "tuning": {"seed_namespace":TUNE_NAMESPACE,"episodes":TUNE_EPISODES,
                   "candidates":[{**asdict(q),
                                  "per_model":{name:float(z[i]) for name,z in tune_values.items()},
                                  "mean_output":float(mean_value[i])} for i,q in enumerate(trial)],
                   "selected":{k:trial[i].name for k,i in winner.items()}},
        "evaluation":{"seed_namespace":EVAL_NAMESPACE,"episodes":EVAL_EPISODES,"models":{}},
        "metric_definition":METRICS,
        "notes":[
            "New tuning and evaluation shock paths are independent of batch 03. Within each split all policies and both voter models see the same episode lengths, external issue draws and vote uniforms.",
            "Static PC/PP and switching use voter responses calibrated for the currently displayed endpoint regime. Votes can share a uniform draw with the Task 2 fitted cell weight.",
            "Wait-based switching from PP to PC uses time since the last meeting. State-based switching adds the number of members with one or more issues and uses public information.",
            "The objective is total team production per round. Meeting rounds already yield zero output; additional rule-switching, disclosure and feedback costs are set to zero for this comparison.",
            "First-best is a full-information reference that selects current outcomes directly. It is an expected-value benchmark, not a sample-path upper bound.",
            "Interval tuning selects one FI period. All families select on tuning paths, using equal weight across the two voter models. Evaluation intervals resample paired paths and are conditional on the fitted behavior and selected policy.",
            "Within-episode changes in displayed rules were not observed in batch 03. The simulator assumes immediate response to the displayed endpoint rule and fixed estimated parameters. No use of K=2 or K=3 in this first comparison.",
        ],
    }
    for name in MODELS:
        records=simulate(cfg,eval_policies,voters[name],gap,eval_paths)
        table={}
        by_name=dict(zip([q.name for q in eval_policies],records))
        fi=trial[winner["fixed_interval"]].name
        for q,a in zip(eval_policies,records):
            vals=pooled(a)
            vals["vs_selected_fixed_vote_output"]=paired_delta(a,by_name[winner_fixed],resamples)
            vals["vs_selected_FI_output"]=paired_delta(a,by_name[fi],resamples)
            table[q.name]={"schedule":asdict(q),"metrics":vals}
            print(name,q.name,
                round(vals["team_output_per_round"],5),
                round(vals["meetings_per_round"],5),
                round(vals["missed_coordination_rate"],5),flush=True)
        output["evaluation"]["models"][name]=table
    OUT.write_text(json.dumps(output,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Selected:",output["tuning"]["selected"])


if __name__ == "__main__":
    main()
