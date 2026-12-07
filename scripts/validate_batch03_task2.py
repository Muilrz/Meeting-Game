"""Task 2 shared-round dependence, held-out dynamic replay and process data."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from meeting_game import draw_episode
from meeting_game.runner import load_episode
from analyze_batch03_task2 import (
    CELLS, ROOT, X_MAX, expit, feature_design, fit, fit_projections, read_data, value_gaps,
)


MODELS = (
    "visible_state_baseline",
    "visible_information_FB_structure",
    "visible_information_FB_with_pivotality",
)
MODES = ("independent", "shared_uniform")
OUT = ROOT / "results/tables/batch03_task2_validation.json"
PROCESS = ROOT / "data/processed/batch03_task2_decisions.jsonl"
REPEATS = 60
METRICS = ("rounds", "eligible_rounds", "coordination_votes", "meetings", "needed_rounds",
           "missed_coordination", "false_coordination", "output", "issue_backlog")


def vote_pattern_probabilities(probs, actual):
    independent = np.prod(np.where(actual, probs, 1-probs), axis=1)
    yes_ceiling = np.min(np.where(actual, probs, 1), axis=1)
    no_floor = np.max(np.where(actual, 0, probs), axis=1)
    return independent, np.maximum(yes_ceiling-no_floor, 0)


def fit_shared_weight(independent, shared):
    """Maximize the scalar mixture likelihood by bisection on its score."""
    span = shared-independent

    def score(w):
        return np.sum(span / np.maximum(independent+w*span, 1e-15))

    if score(0) <= 0:
        return 0.
    if score(1) >= 0:
        return 1.
    lo, hi = 0., 1.
    for _ in range(50):
        mid = (lo+hi)/2
        if score(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def meeting_probability(probs, pc, w):
    independent = np.where(pc, 1-np.prod(1-probs, axis=1), np.prod(probs, axis=1))
    shared = np.where(pc, probs.max(axis=1), probs.min(axis=1))
    return (1-w)*independent+w*shared


def replay_one(cfg, gap, projection, model, coefs, rho, cell, episode):
    env = cfg["env"]
    draw = draw_episode(cfg["base_seed"], episode, env["n"], env["delta"])
    rng = np.random.default_rng(np.random.SeedSequence([20261207, episode]))
    uniform = rng.random((draw.length, REPEATS, 6))
    # Four member draws, a shared threshold, and a draw that selects the mixture branch.
    pc = cell < 2
    threshold = 1 if pc else 4
    rule = "PC" if pc else "PP"
    x = np.zeros((2, REPEATS, 4), dtype=int)
    tau = np.zeros((2, REPEATS), dtype=int)
    totals = np.zeros((2, REPEATS, len(METRICS)))
    team_values = np.zeros((2*REPEATS*4, 12))
    team_values[:, 0] = cell
    team_values[:, 1] = episode
    for t, shocks in enumerate(draw.uniforms):
        grid = tuple(np.minimum(x, X_MAX).reshape(-1, 4).T)
        fb = gap["FB"][grid]
        eq = gap[rule][grid]
        team_values[:, 4] = np.minimum(x, X_MAX).ravel()
        team_values[:, 5] = ((x > 0).sum(axis=2)[..., None]-(x > 0)).ravel()
        team_values[:, 6] = np.repeat(tau.ravel(), 4)
        team_values[:, 8] = fb.ravel()
        team_values[:, 9] = np.repeat(fb.sum(axis=1), 4)
        team_values[:, 10] = eq.ravel()
        team_values[:, 11] = np.repeat(eq.sum(axis=1), 4)
        x_design = feature_design(team_values, projection)[0][model]
        prob = expit(x_design @ coefs).reshape(2, REPEATS, 4)
        eligible = tau > 0
        random_draw = np.broadcast_to(uniform[t, :, :4], prob.shape).copy()
        mixing = uniform[t, :, 5] < rho
        random_draw[1, mixing] = uniform[t, mixing, 4, None]
        votes = (random_draw < prob) & eligible[..., None]
        meeting = votes.sum(axis=2) >= threshold
        need = (fb.sum(axis=1).reshape(tau.shape) >= 0) & eligible
        product = (env["v"]*env["decay"]**x).sum(axis=2)
        totals += np.stack([
            np.ones_like(tau), eligible, votes.sum(axis=2), meeting, need,
            need & ~meeting, meeting & ~need, product*(~meeting), x.sum(axis=2),
        ], axis=2)
        arrival = (shocks[:4] < env["p"]).astype(int)
        x = np.where(meeting[..., None], 0, x+arrival)
        tau = np.where(meeting, 0, tau+1)
    return totals.mean(axis=1)


def observed_totals(cfg, gap):
    raw = ROOT / cfg["output_dir"] / cfg["run_id"]
    totals = np.zeros((4, cfg["episodes"], len(METRICS)))
    for c, cell in enumerate(CELLS):
        for e in range(cfg["episodes"]):
            _, rounds, _ = load_episode(raw / cell / "en_v1" / f"ep{e:04}.jsonl")
            for r in rounds:
                needed = r.tau > 0 and gap["FB"][tuple(np.minimum(r.issues,X_MAX))].sum() >= 0
                totals[c, e] += (1, r.tau > 0, r.votes.sum(), r.outcome, needed,
                                 needed and not r.outcome, r.outcome and not needed,
                                 r.welfare, r.issues.sum())
    return totals


def dynamic_summary(actual, predicted):
    columns = {m: i for i, m in enumerate(METRICS)}
    specs = {
        "individual_coordination_rate": ("coordination_votes","eligible_rounds",4),
        "team_meeting_rate": ("meetings","rounds",1),
        "missed_coordination_rate": ("missed_coordination","needed_rounds",1),
        "false_coordination_rate": ("false_coordination","meetings",1),
        "welfare_per_round": ("output","rounds",1),
        "mean_issue_backlog": ("issue_backlog","rounds",1),
    }
    paired = np.random.default_rng(20261205).integers(0, actual.shape[1], (20_000,actual.shape[1]))
    result = {}
    for i,cell in enumerate(CELLS):
        result[cell] = {}
        for name,(num,den,factor) in specs.items():
            def rat(total):
                denominator = total[..., columns[den]] * factor
                return np.divide(total[..., columns[num]], denominator,
                                 out=np.full(denominator.shape, np.nan), where=denominator > 0)
            observed = rat(actual[i].sum(axis=0))
            simulated = rat(predicted[i].sum(axis=0))
            delta = rat(predicted[i][paired].sum(axis=1))-rat(actual[i][paired].sum(axis=1))
            result[cell][name] = {
                "observed": float(observed), "simulated":float(simulated),
                "simulation_minus_observed":float(simulated-observed),
                "paired_seed_bootstrap_95_ci_conditional_on_fitted_folds":np.nanquantile(delta,[.025,.975]).tolist(),
            }
    return result


def save_process(rows, metadata, fold_ids, visible, pivot, predictions):
    values = ("delta_pi_FB", "delta_W_FB", "delta_pi_EQ", "delta_W_EQ")
    payloads = {}
    for i, row in enumerate(rows):
        c, seed, _, choice, _, _, tau, pivotal = map(int, row[:8])
        item = {
            **metadata[i], "condition": CELLS[c], "episode": seed, "tau": tau,
            "action": "COORDINATE" if choice else "PRODUCE",
            "observed_pivotal_vote": bool(pivotal), "validation_fold": int(fold_ids[i]),
            "full_state_values": dict(zip(values, map(float,row[8:]))),
            "held_out_visible_information_values":dict(zip(values,map(float,visible[i]))),
            "held_out_pivotal_frequency":float(pivot[i]),
            "held_out_p_coordinate":{model:float(predictions[model][i]) for model in MODELS},
        }
        payloads[metadata[i]["call_id"]] = item
    assert len(payloads) == len(rows)
    with PROCESS.open("w",encoding="utf-8",newline="\n") as f:
        for item in payloads.values():
            f.write(json.dumps(item,separators=(",", ":"),allow_nan=False)+"\n")


def main():
    cfg = yaml.safe_load((ROOT/"configs/main_luna_en_v1.yaml").read_text(encoding="utf-8"))
    prior = json.loads((ROOT/"results/tables/batch03_task2_initial.json").read_text(encoding="utf-8"))
    gap,_ = value_gaps(**cfg["env"])
    metadata = []
    rows, rounds = read_data(cfg,gap,metadata)
    c,seed,rid,y = rows[:,:4].astype(int).T
    assert np.array_equal(rid,np.repeat(np.arange(len(rounds)),4))
    actual_votes = y.reshape(-1,4).astype(bool)
    team_cells = c[::4]
    observed = observed_totals(cfg,gap)
    fold_ids = np.zeros(len(y),dtype=int)
    held_out_visible = np.zeros((len(y), 4))
    held_out_pivot = np.zeros(len(y))
    registered = prior["held_out_seed_folds"]
    predictions = {model: np.zeros(len(y)) for model in MODELS}
    dependence = {model: np.zeros(len(rounds)) for model in MODELS}
    simulated = {model:np.zeros((2,*observed.shape)) for model in MODELS}
    weights = {model:[] for model in MODELS}
    for k, fold in enumerate(registered, 1):
        test = np.isin(seed,fold)
        projection = fit_projections(rows,~test)
        designs, pivot, visible = feature_design(rows,projection)
        fold_ids[test] = k
        held_out_visible[test] = visible[test]
        held_out_pivot[test] = pivot[test]
        for model in MODELS:
            x=designs[model]
            b=fit(x[~test],y[~test])
            p=expit(x @ b)
            q_ind,q_shared=vote_pattern_probabilities(p.reshape(-1,4),actual_votes)
            rhos=[fit_shared_weight(q_ind[~test[::4] & (team_cells==i)],
                                    q_shared[~test[::4] & (team_cells==i)]) for i in range(4)]
            weights[model].append(dict(zip(CELLS,rhos)))
            predictions[model][test]=p[test]
            dependence[model][test[::4]]=np.asarray(rhos)[team_cells[test[::4]]]
            for i,rho in enumerate(rhos):
                for episode in fold:
                    simulated[model][:,i,episode]=replay_one(cfg,gap,projection,model,b,rho,i,episode)
        print(f"Finished held-out fold {k}/{len(registered)}",flush=True)
    assert np.all(fold_ids>0)
    assert np.all((held_out_pivot>0)&(held_out_pivot<1))
    save_process(rows,metadata,fold_ids,held_out_visible,held_out_pivot,predictions)
    comparison={}
    for model in MODELS:
        p=predictions[model].reshape(-1,4)
        q_ind,q_shared=vote_pattern_probabilities(p,actual_votes)
        comparison[model]={}
        for i,mode in enumerate(MODES):
            w=dependence[model] if i else np.zeros_like(q_ind)
            q=(1-w)*q_ind+w*q_shared
            m=meeting_probability(p,team_cells<2,w)
            by_cell={}
            for j,cell in enumerate(CELLS):
                mask=team_cells==j
                by_cell[cell]={
                    "shared_weight_mean_over_test_rounds":float(w[mask].mean()),
                    "meeting_rate_observed":float(rounds[mask,1].mean()),
                    "meeting_rate_predicted":float(m[mask].mean()),
                    "meeting_brier":float(np.mean((m[mask]-rounds[mask,1])**2)),
                    "joint_vote_log_loss":float(-np.log(np.maximum(q[mask],1e-15)).mean()),
                }
            assert np.array_equal(simulated[model][i,:,:,0],observed[:,:,0])
            comparison[model][mode]={
                "held_out_joint_vote_log_loss":float(-np.log(np.maximum(q,1e-15)).mean()),
                "held_out_meeting_brier":float(np.mean((m-rounds[:,1])**2)),
                "held_out_observed_state_by_cell":by_cell,
                "dynamic_replay":dynamic_summary(observed,simulated[model][i]),
                "dynamic_paired_seed_sufficient_counts":simulated[model][i].tolist(),
            }
            print(model,mode,"joint",round(comparison[model][mode]["held_out_joint_vote_log_loss"],5),
                  "meeting",round(comparison[model][mode]["held_out_meeting_brier"],5),
                  [(cell, round(v["team_meeting_rate"]["simulated"],4),round(v["welfare_per_round"]["simulated"],4),
                    round(v["missed_coordination_rate"]["simulated"],4)) for cell,v in comparison[model][mode]["dynamic_replay"].items()])
    result={
        "run_id":cfg["run_id"],"observed_episodes":120,"paired_seeds":30,
        "held_out_seed_folds":registered,"process_file":str(PROCESS.relative_to(ROOT).as_posix()),
        "process_rows":len(rows),"dynamic_replays_per_seed_cell_and_spec":REPEATS,
        "dynamic_replay_columns":METRICS,"observed_paired_seed_sufficient_counts":observed.tolist(),
        "shared_mixture_weights_trained_by_fold":weights,
        "comparison":comparison,
        "notes":[
            "Each split withholds the same five external random paths in all four cells. Projections, marginal logits and shared-round weights are estimated on the other 25 paths.",
            "The shared model is a mixture of independent uniform draws and one common uniform draw; each marginal vote probability is preserved. The nonnegative shared weight is fitted separately for each cell using the four-vote pattern likelihood.",
            "Static validation scores only eligible rounds on realized states. Dynamic replay starts at zero, advances issues from the original calendar-period draws, forces production at tau=0 and caps issues only for continuation-value lookup.",
            "All six replay specifications use the same simulated voting uniforms within each paired seed; Monte Carlo replications are averaged before comparing the 30 seed paths.",
            "Dynamic percentile intervals resample paired seeds and condition on the estimated fold models. They do not capture parameter refitting, multiple comparisons or generalization to untested thresholds.",
        ],
    }
    OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
