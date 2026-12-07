"""Finite-state scheduler and Monte Carlo evaluator for Task 3."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations_with_replacement, product

import numpy as np

from analyze_batch03_task2 import X_MAX, expit
from simulate_task3_initial import MODELS


@dataclass(frozen=True)
class Mechanism:
    name: str
    k: int = 1
    minimum: int = 1
    maximum: int = 0
    public: bool = False
    feedback: float = 0.
    kind: str = "vote"


@dataclass(frozen=True)
class Costs:
    meeting: float = 0.
    public: float = 0.
    complexity: float = 0.
    feedback: float = 0.


def action_menu():
    actions = []
    for public in (False, True):
        info = "public" if public else "private"
        actions.extend([
            Mechanism(f"PC-{info}", public=public),
            Mechanism(f"PP-{info}", k=4, public=public),
            Mechanism(f"K2-{info}", k=2, public=public),
            Mechanism(f"K3-{info}", k=3, public=public),
        ])
        actions.extend(
            Mechanism(f"PC-Cmin{m+1}-{info}", minimum=m, public=public)
            for m in (2,3)
        )
        actions.extend(
            Mechanism(f"PP-Cmax{m+1}-{info}", k=4, maximum=m, public=public)
            for m in (4,6,10)
        )
    actions.extend([
        Mechanism("PC-public-feedback",public=True,feedback=.5),
        Mechanism("PP-public-feedback",k=4,public=True,feedback=.5),
    ])
    return actions


def production_environment(env, cap):
    states = np.asarray(list(combinations_with_replacement(range(X_MAX+1),4)))
    code = np.ravel_multi_index(states.T,(X_MAX+1,)*4)
    lookup = np.full((X_MAX+1)**4,-1,dtype=int)
    lookup[code] = np.arange(len(states))
    patterns = np.asarray(list(product((0,1),repeat=4)))
    successor = np.sort(np.minimum(states[:,None,:]+patterns[None,:,:],X_MAX),axis=-1)
    idx = lookup[np.ravel_multi_index(np.moveaxis(successor,-1,0),(X_MAX+1,)*4)]
    weights = (env["p"]**patterns.sum(axis=1)
               *(1-env["p"])**(4-patterns.sum(axis=1)))
    output = (env["v"]*env["decay"]**states).sum(axis=1)
    next_tau = np.minimum(np.arange(cap+1)+1,cap)
    return states,lookup,idx,weights,output,next_tau


def tail_probability(probs,k,rho):
    """Probability of k or more votes under the Task 2 shared-uniform model."""
    if k == 1:
        independent = 1-np.prod(1-probs,axis=-1)
    elif k == 4:
        independent = np.prod(probs,axis=-1)
    else:
        mass = np.ones((*probs.shape[:-1],1))
        for p in np.moveaxis(probs,-1,0):
            updated = np.zeros((*mass.shape[:-1],mass.shape[-1]+1))
            updated[...,:-1] += mass*(1-p[...,None])
            updated[...,1:] += mass*p[...,None]
            mass = updated
        independent = mass[...,k:].sum(axis=-1)
    common = np.sort(probs,axis=-1)[...,-k]
    return (1-rho)*independent+rho*common


def shop_behavior(voters, x, tau, fb, public, k, response, independent, shift=0.):
    cell = np.full(len(x),int(public))
    if k in (1,4):
        cell += 2*(k == 4)
        p = voters.probabilities(cell,x,tau,fb)
        rho = voters.shared_weight[cell[0]]
    else:
        w = { "interpolated": (k-1)/3, "PC-like": 0., "PP-like": 1. }[response]
        p1 = voters.probabilities(cell,x,tau,fb)
        p4 = voters.probabilities(cell+2,x,tau,fb)
        logit = lambda p: np.log(np.clip(p,1e-12,1-1e-12)/np.clip(1-p,1e-12,1))
        p = expit((1-w)*logit(p1)+w*logit(p4))
        rho = (1-w)*voters.shared_weight[cell[0]]+w*voters.shared_weight[cell[0]+2]
    if np.any(shift):
        p = expit(np.log(np.clip(p,1e-12,1-1e-12)/np.clip(1-p,1e-12,1))+shift)
    return p, 0. if independent else rho


@dataclass
class Grid:
    env: dict
    cap: int
    actions: list
    states: np.ndarray
    lookup: np.ndarray
    future_issues: np.ndarray
    shock_probability: np.ndarray
    output: np.ndarray
    future_tau: np.ndarray
    meeting: np.ndarray
    admin: np.ndarray
    need: np.ndarray
    costs: Costs

    def indices(self, x):
        y = np.sort(np.minimum(x,X_MAX),axis=-1)
        return self.lookup[np.ravel_multi_index(y.T,(X_MAX+1,)*4)]

    def expected_next(self,v):
        expected = np.sum(v[self.future_issues]*self.shock_probability[None,:,None],axis=1)
        return expected[:,self.future_tau]

    def action_values(self,v):
        future_p = self.output[:,None]+self.env["delta"]*self.expected_next(v)
        future_c = -self.costs.meeting+self.env["delta"]*v[0,0]
        return future_p[None,...]+self.meeting*(future_c-future_p)[None,...]-self.admin


def build_grid(env, cap, actions, voters, fitted_gaps, scenario_gaps, costs=Costs(),
               response="interpolated", independent=False):
    states,lookup,idx,weights,output,next_tau = production_environment(env,cap)
    tau = np.arange(cap+1)
    shape = len(states),len(tau)
    x = np.repeat(states,len(tau),axis=0)
    t = np.tile(tau,len(states))
    fb = fitted_gaps["FB"][tuple(x.T)]
    need = (scenario_gaps["FB"][tuple(states.T)].sum(axis=-1)[:,None]>=0)&(tau[None,:]>0)
    meeting,admin = [],[]
    cache = {}
    for a in actions:
        eligible = (tau>=a.minimum)&(tau>0)
        forced = (tau>=a.maximum)&(tau>0) if a.maximum else np.zeros_like(tau,dtype=bool)
        if a.kind == "FB":
            rate = need.astype(float)
            bill = np.zeros(shape)
        elif a.kind == "FI":
            rate = np.broadcast_to(forced,shape).astype(float)
            bill = np.zeros(shape)
        elif a.kind == "HS":
            # Head's identity matters. The MC evaluator imposes the persistent head.
            rate = np.zeros(shape)
            bill = np.zeros(shape)
        else:
            key = (a.public,a.k,a.feedback)
            if key not in cache:
                adjustment = a.feedback*np.where(need.ravel()[:,None],1.,-1.)
                p,rho = shop_behavior(voters,x,t,fb,a.public,a.k,response,independent,adjustment)
                cache[key] = tail_probability(p,a.k,rho).reshape(shape)
            rate = np.where(forced,1.,cache[key]*eligible)
            voting = eligible&~forced
            complexity = int(a.k in (2,3) or a.minimum>1 or bool(a.maximum))
            fee = costs.public*a.public*voting+costs.feedback*a.feedback*voting
            bill = np.broadcast_to(fee+costs.complexity*complexity*(tau>0),shape)
        meeting.append(rate)
        admin.append(bill)
    return Grid(env,cap,list(actions),states,lookup,idx,weights,output,next_tau,
                np.asarray(meeting),np.asarray(admin),need,costs)


def optimize(grid, allowed):
    """Solve the capped Bellman problem over the given mechanism menu."""
    allowed = np.asarray(allowed,dtype=int)
    value = np.zeros_like(grid.meeting[0])
    for iteration in range(1,1801):
        q = grid.action_values(value)[allowed]
        update = q.max(axis=0)
        if np.max(np.abs(update-value)) < 1e-8:
            exact_q = grid.action_values(update)[allowed]
            policies = allowed[exact_q.argmax(axis=0)]
            # Tau=0 has forced production under every available mechanism.
            policies[:,0] = allowed[0]
            return policies,float(update[0,0]),iteration
        value=update
    raise RuntimeError("Bellman iteration did not converge")


def q_learning(grid,allowed,checkpoints=(50_000,250_000,1_000_000,3_000_000)):
    """Batched tabular Q-learning using uniformly sampled starts and actions."""
    rng=np.random.default_rng(32112)
    shape=grid.meeting.shape[1:]
    actions=np.asarray(allowed)
    q=np.zeros((int(np.prod(shape)),len(allowed)))
    visits=np.zeros(q.size,dtype=int)
    tsize=shape[1]
    count=0
    snapshots=[]
    for target in checkpoints:
        while count<target:
            batch=min(4096,target-count)
            state=rng.integers(0,len(q),batch)
            choice=rng.integers(0,len(actions),batch)
            x,t=np.divmod(state,tsize)
            a=actions[choice]
            meeting=rng.random(batch)<grid.meeting[a,x,t]
            shock=np.searchsorted(np.cumsum(grid.shock_probability),rng.random(batch),side="right")
            new_x=np.where(meeting,0,grid.future_issues[x,shock])
            new_t=np.where(meeting,0,grid.future_tau[t])
            reward=np.where(meeting,-grid.costs.meeting,grid.output[x])-grid.admin[a,x,t]
            # Center rewards by a constant to stabilize finite-sample updates.
            targets=reward-3.1+grid.env["delta"]*q[new_x*tsize+new_t].max(axis=1)
            cells=state*len(actions)+choice
            touched,which,n=np.unique(cells,return_inverse=True,return_counts=True)
            average=np.bincount(which,weights=targets)/n
            step=np.minimum(.45,3./np.sqrt(visits[touched]+10))
            q.ravel()[touched]+=step*(average-q.ravel()[touched])
            visits[touched]+=n
            count+=batch
        decision=actions[q.argmax(axis=1)].reshape(shape)
        decision[:,0]=actions[0]
        snapshots.append((target,decision.copy()))
    return snapshots


FIELDS=("rounds","output","net","meetings","needed","missed","false","fix_meetings",
        "repaired","arrived","backlog","public_votes","action_change","cap_hits",
        "intermediate_rounds","waiting_limit_rounds","feedback_rounds")


def rollout(grid, policy, voters, fitted_gaps, paths):
    """Evaluate one static rule or policy table on paired paths."""
    length,arrival,uniform=paths
    x=np.zeros((len(length),4),dtype=int)
    elapsed=np.zeros(len(length),dtype=int)
    counts=np.zeros((len(length),len(FIELDS)))
    previous=np.full(len(length),-1)
    uses_intermediate=np.array([a.kind=="vote" and a.k in (2,3) for a in grid.actions])
    uses_waiting_limit=np.array([a.kind=="vote" and (a.minimum>1 or a.maximum>0) for a in grid.actions])
    uses_feedback=np.array([a.feedback>0 for a in grid.actions])
    is_head=np.array([a.kind=="HS" for a in grid.actions])
    if isinstance(policy,int):
        constant=policy
    else:
        constant=None
    for t in range(len(arrival)):
        active=length>t
        xx=x[active]
        raw_tau=elapsed[active]
        tau=np.minimum(raw_tau,grid.cap)
        s=grid.indices(xx)
        a=np.full(len(s),constant) if constant is not None else policy[s,tau]
        need=grid.need[s,tau]
        p=grid.meeting[a,s,tau].copy()
        disclosure=np.zeros(len(s),dtype=bool)
        for index in np.unique(a):
            rule=grid.actions[index]
            mask=a==index
            if rule.kind=="HS":
                logged=xx[mask]
                fb=fitted_gaps["FB"][tuple(np.minimum(logged,X_MAX).T)]
                pp,_=shop_behavior(voters,logged,raw_tau[mask],fb,rule.public,1,"interpolated",False)
                p[mask]=pp[:,0]*(raw_tau[mask]>0)
            if rule.public:
                disclosure[mask]=(raw_tau[mask]>=rule.minimum)&(
                    (raw_tau[mask]<rule.maximum) if rule.maximum else True)
        meeting=uniform[t,active,0]<p
        incoming=arrival[t,active]&(~meeting[:,None])
        output=(grid.env["v"]*grid.env["decay"]**xx).sum(axis=1)*(~meeting)
        admin=grid.admin[a,s,tau]+disclosure*grid.costs.public*is_head[a]
        net=output-grid.costs.meeting*meeting-admin
        backlog=xx.sum(axis=1)
        before=previous[active]
        changes=(raw_tau>0)&(before>=0)&(before!=a)
        counts[active]+=np.stack([np.ones(len(s)),output,net,meeting,need,need&~meeting,
                                  meeting&~need,meeting&(backlog>0),meeting*backlog,
                                  incoming.sum(axis=1),backlog,disclosure,changes,
                                  (raw_tau>grid.cap)|(xx.max(axis=1)>X_MAX),
                                  (raw_tau>0)&uses_intermediate[a],
                                  (raw_tau>0)&uses_waiting_limit[a],
                                  disclosure&uses_feedback[a]],axis=1)
        previous[active]=np.where(raw_tau>0,a,before)
        x[active]=np.where(meeting[:,None],0,xx+incoming)
        elapsed[active]=np.where(meeting,0,raw_tau+1)
    return counts


def summarize(rows):
    r=rows.sum(axis=0)
    (t,output,net,c,need,missed,false,repaired_meet,repaired,arrived,backlog,public,
     changes,truncated,mid,wait,feedback)=r
    return {
        "net_per_round":net/t,"gross_per_round":output/t,
        "mean_episode_net":float(rows[:,2].mean()),"mean_episode_gross":float(rows[:,1].mean()),
        "meeting_rate":c/t,"missed_rate":missed/need if need else None,
        "false_rate":false/c if c else None,"repair_precision":repaired_meet/c if c else None,
        "repair_coverage":repaired/arrived if arrived else None,"mean_backlog":backlog/t,
        "public_round_share":public/t,"mechanism_change_rate":changes/t,"cap_exceeded_share":truncated/t,
        "intermediate_threshold_share":mid/t,"waiting_limit_share":wait/t,"feedback_share":feedback/t,
    }


def paired_gain(candidate,ref,indices):
    ca=candidate[indices].sum(axis=1)
    rb=ref[indices].sum(axis=1)
    delta=ca[:,2]/ca[:,0]-rb[:,2]/rb[:,0]
    return {
        "estimate":float(summarize(candidate)["net_per_round"]-summarize(ref)["net_per_round"]),
        "bootstrap_95_ci":np.quantile(delta,[.025,.975]).tolist(),
    }
