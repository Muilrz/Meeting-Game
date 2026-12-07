"""Run Task 3 scheduling, ablations and robustness on paired simulated paths."""

from __future__ import annotations

import json
from dataclasses import asdict

import numpy as np
import yaml

from analyze_batch03_task2 import ROOT, value_gaps
from simulate_task3_initial import MODELS, environment_paths, fit_voters
from task3_mdp import (
    Costs, Mechanism, action_menu, build_grid, optimize, paired_gain,
    q_learning, rollout, summarize,
)


CAP = 32
TUNE_N, EVAL_N = 360, 1000
TUNE_SEED, EVAL_SEED = 32103, 32104
OUT = ROOT/"results/tables/task3_scheduling_results.json"
POLICY = ROOT/"results/tables/task3_policy_tables.json"
OPERATING = Costs(meeting=.08,public=.08,complexity=.025,feedback=.06)


def simulation_paths(env, seed, n):
    return environment_paths({"env":env},seed,n)


def evaluated(items, grid, voters, gap, paths, indices, ref_name):
    counts = {name:rollout(grid,policy,voters,gap,paths) for name,policy in items.items()}
    ref=counts[ref_name]
    return {name:{**summarize(rows),"vs_reference":paired_gain(rows,ref,indices)}
            for name,rows in counts.items()}


def best_families(actions, grid, voters, gap, paths):
    choices = {"supported": [],"FI":[],"PC-Cmin":[],"PP-Cmax":[],"all_static":[]}
    tuning={}
    for i,a in enumerate(actions):
        if a.feedback or a.kind=="FB":
            continue
        row=summarize(rollout(grid,i,voters,gap,paths))
        tuning[a.name]=row["net_per_round"]
        choices["all_static"].append(i)
        if a.kind=="FI":
            choices["supported"].append(i)
            choices["FI"].append(i)
        elif a.kind=="vote" and a.k in (1,4) and a.minimum==1 and not a.maximum:
            choices["supported"].append(i)
        elif a.name.startswith("PC-Cmin"):
            choices["PC-Cmin"].append(i)
        elif a.name.startswith("PP-Cmax"):
            choices["PP-Cmax"].append(i)
    return {k:max(nums,key=lambda i:tuning[actions[i].name]) for k,nums in choices.items()},tuning


def result_model_names(names, actions, policies, grid):
    entries={}
    vectors=((0,0,0,0),(0,0,0,1),(0,0,0,2),(0,0,0,3),(0,0,1,1),(0,0,1,2),(0,1,1,1),(1,1,1,1))
    times=(1,2,3,4,6,8,12,20)
    for name in names:
        a=policies[name]
        entries[name] = {
            "table":a.tolist(), "sample_wait_columns":times,
            "representative_states":{str(v):[actions[i].name for i in a[grid.indices(np.array([v]))[0],list(times)]]
                                      for v in vectors},
        }
    return entries


def main():
    cfg=yaml.safe_load((ROOT/"configs/main_luna_en_v1.yaml").read_text(encoding="utf-8"))
    env=cfg["env"]
    fitted,_=value_gaps(**env)
    fitted_voters=fit_voters(cfg,fitted)
    structural,baseline=fitted_voters[MODELS[1]],fitted_voters[MODELS[0]]
    actions=action_menu()
    menu_size=len(actions)
    actions += [Mechanism(f"FI-{i}",maximum=i-1,kind="FI") for i in range(2,16)]
    actions += [Mechanism("HS-1-private",kind="HS"),Mechanism("HS-1-public",public=True,kind="HS"),
                Mechanism("first-best",kind="FB")]
    by_name={a.name:i for i,a in enumerate(actions)}
    allowed=[by_name[k] for k in ("PC-private","PC-public","PP-private","PP-public")]
    extended=list(range(menu_size-2))
    tune=simulation_paths(env,TUNE_SEED,TUNE_N)
    test=simulation_paths(env,EVAL_SEED,EVAL_N)
    indices=np.random.default_rng(32113).integers(0,EVAL_N,(3000,EVAL_N))
    primary=build_grid(env,CAP,actions,structural,fitted,fitted)
    descriptive=build_grid(env,CAP,actions,baseline,fitted,fitted)
    optimum={}
    policies={}

    def solve(name,grid,menu):
        p,value,iterations=optimize(grid,menu)
        optimum[name]={"expected_discounted_net_from_reset":value,"iterations":iterations}
        policies[name]=p
        return p

    best,tuning=best_families(actions,primary,structural,fitted,tune)
    fixed_names=[actions[i].name for i in allowed]
    static={a.name:i for i,a in enumerate(actions)
            if a.name in fixed_names or (a.kind=="vote" and a.k in (2,3) and not a.feedback)
            or a.kind in ("HS","FB")}
    static.update({actions[i].name:i for i in best.values()})
    ref=actions[best["supported"]].name
    print("Static tuning complete; support-limited reference:",ref,flush=True)

    solve("DP-supported",primary,allowed)
    solve("DP-supported-state-fit",descriptive,allowed)
    solve("DP-K-only-public",primary,[by_name["PC-public"],by_name["PP-public"]])
    solve("DP-K-only-private",primary,[by_name["PC-private"],by_name["PP-private"]])
    solve("DP-disclosure-only-PC",primary,[by_name["PC-private"],by_name["PC-public"]])
    solve("DP-extended-no-feedback",primary,extended)

    heuristic=np.full_like(policies["DP-supported"],by_name["PP-public"])
    heuristic[(primary.states>0).sum(axis=1)>=2]=by_name["PC-public"]
    heuristic[:,12:]=by_name["PC-public"]
    heuristic[:,0]=by_name["PP-public"]
    policies["interpretable-switch"]=heuristic
    print("Capped Bellman policies solved",flush=True)

    learning=q_learning(primary,allowed)
    for interactions,p in learning:
        policies[f"Q-learning-{interactions}"]=p
    print("Q-learning sampled",learning[-1][0],"transitions",flush=True)

    zero_cost_policy_names=tuple(policies)
    core={**static,**policies}
    results={
        "case":"batch 03, Task 2 calibrated parameterized behavior",
        "tuning":{"seed":TUNE_SEED,"episodes":TUNE_N,
                  "selected":{k:actions[v].name for k,v in best.items()},"static_net_per_round":tuning},
        "evaluation":{"seed":EVAL_SEED,"episodes":EVAL_N,"team_rounds":int(test[0].sum()),
                      "reference":ref,"gross_objective":{},"operating_cost_scenario":{},"robustness":{}},
        "optimal_values":optimum,
        "state_cap":{"issues_per_member":6,"time_since_meeting":CAP,"sorted_issue_states":len(primary.states)},
        "mechanisms":[asdict(a) for a in actions],
        "operating_cost_assumptions":asdict(OPERATING),
        "treatment_notes":[
            "The empirically observed mechanism menu uses K=1 and K=4 with fixed private/public configurations. Applying these response functions after adaptive switches assumes immediate response to the displayed regime and no additional history dependence.",
            "K=2/3 interpolates the endpoint vote logits and the shared-weight component on the baseline scenario. The PC-like and PP-like scenarios use endpoint responses while keeping the actual intermediate counting threshold.",
            "PC-Cmin and PP-Cmax reuse member responses from the corresponding base rules while imposing the waiting limits. HS gives persistent member 1 the decision and uses that member's PC response as a proxy. FI and first-best do not rely on fitted votes.",
            "Feedback is enabled only in a separately labeled scenario. It adds or subtracts 0.5 from a vote's log odds according to the direction of the first-best advice. This adjustment is a scenario input, not an empirical estimate.",
            "Gross output includes zero output in meeting rounds. Operating costs are additional hypothetical normalized costs, only applied in the cost scenario.",
            "Arrivals use Bernoulli draws aligned by calendar period. Every evaluation shares the same 1,000 fresh seed paths; paired intervals condition on fitted behavior and fixed policies. Random ending at delta=0.98 makes expected undiscounted episode output equal discounted total output in the corresponding continuing formulation.",
            "The Bellman optimizer uses sorted issue counts and caps issues at six and elapsed time at 32 for decisions. Replay retains uncapped issues and elapsed time in environment evolution. HS uses literal first member identity.",
            "Q-learning uses a generative simulator, uniformly sampled starts and actions, centered rewards, and the same support-limited action set. Transition counts do not represent LLM calls.",
        ],
    }
    for label,g,v in ((MODELS[1],primary,structural),(MODELS[0],descriptive,baseline)):
        results["evaluation"]["gross_objective"][label]=evaluated(core,g,v,fitted,test,indices,ref)
        print("Evaluated gross objective:",label,flush=True)

    cg=build_grid(env,CAP,actions,structural,fitted,fitted,OPERATING)
    operating_best,operating_tune=best_families(actions,cg,structural,fitted,tune)
    cost_ref=actions[operating_best["supported"]].name
    solve("DP-operating-supported",cg,allowed)
    solve("DP-operating-extended",cg,extended)
    solve("DP-operating-feedback-scenario",cg,list(range(menu_size)))
    cost_items={
        **{name:by_name[name] for name in dict.fromkeys(
            fixed_names+[cost_ref,actions[operating_best["FI"]].name,actions[operating_best["all_static"]].name]
        )},
        **{name:policies[name] for name in ("DP-supported","DP-extended-no-feedback",
                                           "DP-operating-supported","DP-operating-extended",
                                           "DP-operating-feedback-scenario")},
    }
    results["evaluation"]["operating_cost_scenario"]={
        "reference":cost_ref,"best_static_all_menus":actions[operating_best["all_static"]].name,
        "tuning":operating_tune,
        "policies":evaluated(cost_items,cg,structural,fitted,test,indices,cost_ref),
    }
    print("Evaluated operating costs",flush=True)

    limited={ref:static[ref],actions[best["FI"]].name:best["FI"],
             "K2-public":by_name["K2-public"],
             "DP-supported":policies["DP-supported"],
             "DP-extended-no-feedback":policies["DP-extended-no-feedback"],
             "interpretable-switch":heuristic}
    scenarios={
        "low_issues":{"p":.07},
        "high_issues":{"p":.13},
        "independent_votes":{"independent":True},
        "intermediate_PC_like":{"response":"PC-like"},
        "intermediate_PP_like":{"response":"PP-like"},
    }
    for label,options in scenarios.items():
        alt_env={**env,**({ "p":options["p"] } if "p" in options else {})}
        alt_gaps=fitted if "p" not in options else value_gaps(**alt_env)[0]
        alt_grid=build_grid(alt_env,CAP,actions,structural,fitted,alt_gaps,
                            response=options.get("response","interpolated"),
                            independent=options.get("independent",False))
        alt_paths=test if "p" not in options else simulation_paths(alt_env,EVAL_SEED,EVAL_N)
        results["evaluation"]["robustness"][label]=evaluated(
            limited,alt_grid,structural,fitted,alt_paths,indices,ref)
        print("Evaluated robustness:",label,flush=True)

    cost_robustness={}
    cost_alternatives={
        cost_ref:by_name[cost_ref],
        actions[operating_best["all_static"]].name:operating_best["all_static"],
        "DP-operating-supported":policies["DP-operating-supported"],
        "DP-operating-extended":policies["DP-operating-extended"],
        "DP-operating-feedback-scenario":policies["DP-operating-feedback-scenario"],
    }
    for response in ("PC-like","PP-like"):
        alternative=build_grid(env,CAP,actions,structural,fitted,fitted,OPERATING,response=response)
        cost_robustness[response]=evaluated(cost_alternatives,alternative,structural,fitted,test,indices,cost_ref)
    results["evaluation"]["operating_cost_scenario"]["intermediate_response_sensitivity"]=cost_robustness

    metrics=results["evaluation"]["gross_objective"][MODELS[1]]
    switching={}
    for candidate,reference in (("DP-supported", ref),("interpretable-switch",ref),
                                ("DP-supported","interpretable-switch")):
        a,b=metrics[candidate],metrics[reference]
        gross_gain=a["net_per_round"]-b["net_per_round"]
        excess=a["mechanism_change_rate"]-b["mechanism_change_rate"]
        switching[f"{candidate} vs {reference}"]={
            "output_gain_per_round":gross_gain,"additional_changes_per_round":excess,
            "break_even_extra_cost_per_change":float(gross_gain/excess) if excess>0 else None,
        }
    results["evaluation"]["post_hoc_switch_cost_break_even"]=switching
    for name in ("DP-supported","DP-extended-no-feedback"):
        pdata=results["evaluation"]["gross_objective"][MODELS[1]][name]
        print(name,pdata["net_per_round"],pdata["vs_reference"],flush=True)
    policy_names=tuple(policies)
    compact=result_model_names(policy_names,actions,policies,primary)
    POLICY.write_text(json.dumps({
        "states":primary.states.tolist(),"elapsed_columns":list(range(CAP+1)),
        "mechanisms":[a.name for a in actions],"policies":compact,
    },indent=2)+"\n",encoding="utf-8")
    results["policies_file"]=str(POLICY.relative_to(ROOT).as_posix())
    results["zero_cost_policy_names"]=zero_cost_policy_names
    OUT.write_text(json.dumps(results,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
