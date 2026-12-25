"""Supplementary analysis behind docs/RESEARCH_REPORT.md. Offline, read-only on data/raw.

Exploratory: these comparisons were chosen after seeing the formal results.

1. Losses against the first best. For any play, expected total output equals the
   first-best value minus the expected sum of per-round decision losses
   (performance difference identity; random termination plays the role of delta).
   Summing losses instead of realised output removes luck in issue arrivals.
2. Sensitivity of each threshold to the members' stated objective.
3. Who blocks needed meetings, and how votes line up.
4. Batch 03 as an independent check, and its simulated two-vote prediction.
5. Purely selfish rational play under each threshold (project equilibrium solver).

The first best is solved here on its own (sorted states, larger grid), so it also
cross-checks meeting_game.dp.
"""

from __future__ import annotations

import argparse
import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

from meeting_game.counterfactual import equilibrium_reference, first_best_reference
from meeting_game.episode import draw_episode
from meeting_game.game import MeetingGame
from meeting_game.rules import ksv
from meeting_game.runner import EnvParams

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/or4ai_story"
RUNS = {"new_public": "or4ai_formal_public_v1", "new_private": "or4ai_formal_private_v1",
        "batch03": "phase1_6_batch03_luna_en_v1"}
GOAL = {"en_v1": "N", "en_v1_self": "S", "en_v1_team": "T"}
K = {"PC": 1, "K2": 2, "PP": 4}
SEED = {"new": 30000, "batch03": 10000}
N, P, DELTA, XMAX = 4, 0.1, 0.98, 12
REPS = 10000


# ---------------------------------------------------------------- first best
def solve_first_best():
    states = list(itertools.combinations_with_replacement(range(XMAX + 1), N))
    index = {s: i for i, s in enumerate(states)}
    x = np.array(states)
    flow = (0.5 ** x).sum(1)
    nxt, prob = [], []
    for xi in itertools.product([0, 1], repeat=N):
        moved = np.sort(np.minimum(x + np.array(xi), XMAX), axis=1)
        nxt.append([index[tuple(m)] for m in moved])
        prob.append(np.prod([P if a else 1 - P for a in xi]))
    nxt, prob = np.array(nxt), np.array(prob)
    v = np.zeros(len(states))
    while True:
        produce = flow + DELTA * prob @ v[nxt]
        meet = DELTA * v[0]
        new = np.maximum(produce, meet)
        if np.abs(new - v).max() < 1e-11:
            return index, produce, np.full(len(v), meet), v[0]
        v = new


INDEX, Q_P, Q_C, V0 = solve_first_best()


def gain(issues):
    """Team gain of meeting now over producing now, first best afterwards."""
    i = INDEX[tuple(sorted(min(a, XMAX) for a in issues))]
    return Q_C[i] - Q_P[i]


# ---------------------------------------------------------------- logs
def read_cell(args):
    batch, info, folder = args
    rule = folder.parent.name.split("-")[0]
    rows = []
    for path in sorted(folder.glob("ep*.jsonl")):
        with path.open(encoding="utf8") as f:
            for line in f:
                if line.startswith('{"type": "round"'):
                    r = json.loads(line)
                    g = gain(r["issues"])
                    met = r["outcome"] == "C"
                    rows.append(dict(
                        batch=batch, info=info, k=K[rule], goal=GOAL[folder.name],
                        path=int(path.stem[2:]), period=r["period"], tau=r["tau"], forced=r["forced"],
                        met=met, issues=tuple(r["issues"]), votes=tuple(int(a) for a in r["votes"]),
                        gain=g, needed=(not r["forced"]) and g > 1e-9,
                        early_loss=max(-g, 0.0) if met else 0.0,
                        miss_loss=max(g, 0.0) if not met and not r["forced"] else 0.0,
                        output=r["welfare"]))
    return rows


def load():
    jobs = []
    for name, run in RUNS.items():
        for cell in sorted((ROOT / "data/raw" / run).iterdir()):
            for folder in sorted(cell.iterdir()):
                jobs.append((name.split("_")[0], cell.name.split("-")[1], folder))
    with ProcessPoolExecutor(8) as pool:
        df = pd.DataFrame([r for part in pool.map(read_cell, jobs) for r in part])
    df["loss"] = df.early_loss + df.miss_loss
    df["n_yes"] = [sum(v) for v in df.votes]
    df["n_hit"] = [sum(a > 0 for a in s) for s in df.issues]
    return df


# ---------------------------------------------------------------- bootstrap by path
def boot_weights(seed=30001):
    ix = np.random.default_rng(seed).integers(0, 30, (REPS, 30))
    w = np.stack([np.bincount(i, minlength=30) for i in ix]).astype(float)
    return np.vstack([np.ones(30), w])


W = boot_weights()


def ratio(df, num, den=None, weights=W):
    """Ratio of path sums: first entry is the estimate, the rest are bootstrap draws."""
    a = df.groupby("path")[num].sum().reindex(range(30), fill_value=0).to_numpy(float)
    b = (df.groupby("path").size() if den is None else df.groupby("path")[den].sum())
    b = b.reindex(range(30), fill_value=0).to_numpy(float)
    y, d = weights @ a, weights @ b
    return np.divide(y, d, out=np.full_like(y, np.nan), where=d > 0)


def ci(x, **labels):
    return dict(**labels, estimate=x[0], low=np.nanquantile(x[1:], .025), high=np.nanquantile(x[1:], .975))


# ---------------------------------------------------------------- benchmarks on the same paths
def replay(base_seed, rule):
    out = []
    for e in range(30):
        d = draw_episode(base_seed, e, N, DELTA)
        x, tau, total = np.zeros(N, int), 0, 0.0
        for t in range(d.length):
            if tau > 0 and rule(x, tau):
                x, tau = np.zeros(N, int), 0
            else:
                total += (0.5 ** x).sum()
                x, tau = x + (d.uniforms[t, :N] < P), tau + 1
        out.append((e, d.length, total))
    return pd.DataFrame(out, columns=["path", "length", "output"])


def benchmarks():
    rules = {"first_best": lambda x, tau: gain(x) > 1e-9}
    rules.update({f"timer_{T}": (lambda x, tau, T=T: tau >= T) for T in range(3, 13)})
    return {(b, name): replay(s, rule) for b, s in SEED.items() for name, rule in rules.items()}


# ---------------------------------------------------------------- analyses
def by_cell(df):
    return {key: g for key, g in df.groupby(["batch", "info", "k", "goal"])}


def outcomes(cells, bench):
    rows = []
    for (b, i, k, g), d in cells.items():
        opt = d[~d.forced]
        fb = bench[b, "first_best"]
        needed = opt[opt.needed]
        eff = ci(ratio(d, "output") / ((W @ fb.output.to_numpy()) / (W @ fb.length.to_numpy())))
        rows.append(dict(
            batch=b, info=i, k=k, goal=g, rounds=len(d), output=d.output.mean(),
            efficiency=eff["estimate"], efficiency_low=eff["low"], efficiency_high=eff["high"], meetings=int(d.met.sum()),
            meet_rate=d.met.mean(), yes_rate=opt.n_yes.sum() / (4 * len(opt)),
            votes_in_meetings=opt.n_yes[opt.met].sum() / opt.n_yes.sum(),
            loss=d.loss.mean(), early_loss=d.early_loss.mean(), miss_loss=d.miss_loss.mean(),
            needed=len(needed), missed=int((~needed.met).sum())))
    return pd.DataFrame(rows)


def benchmark_table(cells, bench):
    rows = []
    for (b, name), d in bench.items():
        rows.append(dict(batch=b, policy=name, output=d.output.sum() / d.length.sum(),
                         efficiency=d.output.sum() / bench[b, "first_best"].output.sum()))
    table = pd.DataFrame(rows)
    # Is a plain timer better than letting the team vote?
    timer = bench["new", "timer_7"].set_index("path")
    versus = []
    for key, d in cells.items():
        if key[0] == "new":
            t = (W @ timer.output.to_numpy()) / (W @ timer.length.to_numpy())
            versus.append(ci(ratio(d, "output") - t, info=key[1], k=key[2], goal=key[3]))
    return table, pd.DataFrame(versus)


def goal_sensitivity(cells):
    rows = []
    for metric, sign in (("output", 1), ("loss", -1)):
        y = {key[1:]: sign * ratio(d, metric) for key, d in cells.items() if key[0] == "new"}
        eq = {}
        for key, d in cells.items():
            if key[0] == "new":
                m = d.groupby("path")[metric].mean().reindex(range(30)).to_numpy()
                eq[key[1:]] = sign * (W @ m) / 30
        for weight, v in (("rounds", y), ("episodes", eq)):
            def add(name, x):
                rows.append(ci(x, metric=metric, weight=weight, contrast=name))
            span = {}
            for i, k in (("public", 1), ("public", 2), ("public", 4), ("private", 1), ("private", 4)):
                span[i, k] = v[i, k, "T"] - v[i, k, "S"]
                add(f"T-S|{i}|K{k}", span[i, k])
                add(f"N-S|{i}|K{k}", v[i, k, "N"] - v[i, k, "S"])
                add(f"T-N|{i}|K{k}", v[i, k, "T"] - v[i, k, "N"])
            add("span K4 - span K2 |public", span["public", 4] - span["public", 2])
            add("span K4 - span K1 |public", span["public", 4] - span["public", 1])
            add("span K1 - span K2 |public", span["public", 1] - span["public", 2])
            for g in "SNT":
                add(f"K2-K1|public|{g}", v["public", 2, g] - v["public", 1, g])
                add(f"K2-K4|public|{g}", v["public", 2, g] - v["public", 4, g])
                add(f"public-private|K1|{g}", v["public", 1, g] - v["private", 1, g])
                add(f"public-private|K4|{g}", v["public", 4, g] - v["private", 4, g])
            add("selfish K2 - team K4 |public", v["public", 2, "S"] - v["public", 4, "T"])
            add("selfish K2 - team K1 |public", v["public", 2, "S"] - v["public", 1, "T"])
            add("neutral K2 - team K1 |public", v["public", 2, "N"] - v["public", 1, "T"])
            info, goal = (v["public", 4, "N"] - v["private", 4, "N"], v["private", 4, "T"] - v["private", 4, "N"])
            both = v["public", 4, "T"] - v["private", 4, "N"]
            add("K4 info only", info)
            add("K4 goal only", goal)
            add("K4 both", both)
            add("K4 overlap (both - info - goal)", both - info - goal)
    return pd.DataFrame(rows)


def members(d):
    """One row per vote."""
    d = d[~d.forced]
    long = pd.DataFrame(dict(
        path=np.repeat(d.path.to_numpy(), N), needed=np.repeat(d.needed.to_numpy(), N),
        met=np.repeat(d.met.to_numpy(), N), n_yes=np.repeat(d.n_yes.to_numpy(), N),
        n_hit=np.repeat(d.n_hit.to_numpy(), N), own=np.concatenate(d.issues.to_numpy()).astype(int),
        yes=np.concatenate(d.votes.to_numpy()).astype(int)))
    return long


def blockers(cells):
    rows, dose = [], []
    for (b, i, k, g), d in cells.items():
        m = members(d)
        lab = dict(batch=b, info=i, k=k, goal=g)
        clean = m[(m.own == 0) & (m.n_hit > 0)]
        for h, s in clean.groupby("n_hit"):
            dose.append(ci(ratio(s, "yes"), **lab, peers_with_issues=int(h), votes=len(s)))
        if k != 4:
            continue
        fail = d[d.needed & ~d.met]
        no = m[m.needed & ~m.met & (m.yes == 0)]
        blocker_clean = [all(x == 0 for x, v in zip(s, a) if v == 0) for s, a in zip(fail.issues, fail.votes)]
        need = m[m.needed]
        rows.append(dict(**lab, needed=int(d.needed.sum()), failed=len(fail),
                         no_votes=len(no), no_votes_clean=(no.own == 0).mean(),
                         only_clean_blocked=np.mean(blocker_clean),
                         one_short=(fail.n_yes == 3).mean(),
                         one_short_clean=np.mean([c for c, y in zip(blocker_clean, fail.n_yes) if y == 3]),
                         yes_when_needed_affected=need[need.own > 0].yes.mean(),
                         yes_when_needed_clean=need[need.own == 0].yes.mean(),
                         meetings=int(d.met.sum()), early=int((d.met & ~d.needed).sum())))
    return pd.DataFrame(rows), pd.DataFrame(dose)


def alignment(cells):
    """All-yes frequency against votes that ignore the state, and against votes
    that are independent given what each member sees."""
    rows = []
    for (b, i, k, g), d in cells.items():
        if k != 4:
            continue
        v = d[~d.forced].reset_index(drop=True)
        m = members(d)
        p = m.yes.mean()
        m["round"] = np.repeat(np.arange(len(v)), N)
        m["tau"] = np.repeat(np.minimum(v.tau.to_numpy(), 10), N)
        m["hit"] = m.n_hit
        see = ["own", "tau"] if i == "private" else ["own", "tau", "hit"]
        m["own"] = m.own.clip(upper=3)
        grp = m.groupby(see).yes
        cond = grp.transform("mean")
        joint = cond.groupby(m["round"]).prod().mean()
        rows.append(dict(batch=b, info=i, goal=g, yes_rate=p, blind=p ** 4, given_view=joint,
                         observed=(v.n_yes == 4).mean()))
    return pd.DataFrame(rows)


def quorum(cells):
    """Among rounds that need a meeting: could the affected members alone trigger it?"""
    rows = []
    for (b, i, k, g), d in cells.items():
        need = d[d.needed]
        met = d[d.met]
        yes = members(d)
        yes = yes[yes.met & (yes.yes == 1)]
        rows.append(dict(batch=b, info=i, k=k, goal=g, needed=len(need),
                         **{f"need_hit_ge{j}": (need.n_hit >= j).mean() for j in range(1, 5)},
                         meetings=len(met), quorum_affected=(met.n_hit >= k).mean(),
                         yes_from_affected=(yes.own > 0).mean()))
    # The same shares under first-best play on the same paths.
    hits = []
    for e in range(30):
        dr = draw_episode(SEED["new"], e, N, DELTA)
        x, tau = np.zeros(N, int), 0
        for t in range(dr.length):
            if tau > 0 and gain(x) > 1e-9:
                hits.append(int((x > 0).sum()))
                x, tau = np.zeros(N, int), 0
            else:
                x, tau = x + (dr.uniforms[t, :N] < P), tau + 1
    hits = np.array(hits)
    rows.append(dict(batch="new", info="first_best", k=0, goal="-", needed=len(hits),
                     **{f"need_hit_ge{j}": (hits >= j).mean() for j in range(1, 5)}, meetings=len(hits)))
    return pd.DataFrame(rows)


def retally(cells):
    """Count the same votes under another threshold (one round ahead, states held fixed)."""
    rows = []
    for (b, i, k, g), d in cells.items():
        v = d[~d.forced]
        for new in (1, 2, 3, 4):
            met = v.n_yes >= new
            loss = np.where(met, np.maximum(-v.gain, 0), np.maximum(v.gain, 0))
            rows.append(dict(batch=b, info=i, votes_from=k, goal=g, counted_as=new,
                             meet_share=met.mean(), loss_per_vote_round=loss.mean()))
    return pd.DataFrame(rows)


def prediction(cells, bench):
    """Two-vote forecasts registered in claude_analysis/FULL_REPORT.md section 5.3."""
    d = cells["new", "public", 2, "N"]
    fb = bench["new", "first_best"]
    v = members(d)
    fb_rate = (W @ fb.output.to_numpy()) / (W @ fb.length.to_numpy())
    v["converted"] = v.yes * v.met
    return pd.DataFrame([
        ci(ratio(d, "output"), quantity="output per round", forecast=3.14),
        ci(ratio(d, "output") / fb_rate, quantity="efficiency", forecast=0.976),
        ci(ratio(d, "met"), quantity="meeting rate", forecast=0.11),
        ci(ratio(v, "yes"), quantity="yes rate", forecast=0.127),
        ci(ratio(v, "converted", "yes"), quantity="votes inside meetings", forecast=0.55)])


def replication(cells):
    """Information effect under unanimity, neutral prompt, in each batch on its own paths."""
    rows = []
    for b in ("batch03", "new"):
        for k in (1, 4):
            a, z = cells[b, "private", k, "N"], cells[b, "public", k, "N"]
            for name, f in dict(
                    output=lambda d: ratio(d, "output"), loss=lambda d: ratio(d, "loss"),
                    meet_rate=lambda d: ratio(d, "met"),
                    yes_rate=lambda d: ratio(members(d), "yes"),
                    clean_yes_when_needed=lambda d: ratio(members(d).query("needed and own == 0"), "yes"),
                    affected_yes_when_needed=lambda d: ratio(members(d).query("needed and own > 0"), "yes"),
            ).items():
                x, y = f(a), f(z)
                rows.append(ci(y - x, batch=b, k=k, metric=name, private=x[0], public=y[0]))
    return pd.DataFrame(rows)


def equilibrium_row(args):
    """Selfish equilibrium for one threshold and environment (one equilibrium; others may exist,
    including the trivial one in which nobody ever asks for a meeting when K > 1)."""
    k, info, p, decay = args
    base = EnvParams(p=p, decay=decay).config("PC")
    config = replace(base, rule=ksv(k))
    row = dict(k=k, info=info, p=p, decay=decay)
    best = first_best_reference(config, 6)
    try:
        ref = equilibrium_reference(config, 6, info=info)
    except RuntimeError as error:
        return dict(row, note=str(error))
    row["value_ratio"] = ref_value(ref) / ref_value(best)
    policy, fb_policy, total, top, rounds, met, hits = ref.policy(), best.policy(), 0.0, 0.0, 0, 0, []
    for e in range(30):
        draw = draw_episode(SEED["new"], e, N, DELTA)
        game, ideal = MeetingGame(config, draw), MeetingGame(config, draw)
        while not game.done:
            r = game.step(policy(game.state()))
            total, rounds, met = total + r.welfare, rounds + 1, met + int(r.outcome)
        while not ideal.done:
            r = ideal.step(fb_policy(ideal.state()))
            top += r.welfare
            if r.outcome:
                hits.append(int((r.issues > 0).sum()))
    for j in (2, 3, 4):
        row[f"fb_meet_share_ge{j}_affected"] = float(np.mean(np.array(hits) >= j)) if hits else np.nan
    return dict(row, output=total / rounds, efficiency=total / top, meet_rate=met / rounds, note="")


def rational():
    jobs = [(k, "public", p, d) for p in (.05, .1, .2) for d in (.3, .5, .7) for k in (1, 2, 3, 4)]
    jobs += [(k, "private", .1, .5) for k in (1, 2, 4)]
    with ProcessPoolExecutor(10) as pool:
        return pd.DataFrame(pool.map(equilibrium_row, jobs))


def ref_value(ref):
    zero = ref.space.x_index(np.zeros(N, int))
    return float(ref.q_produce[:, zero, 0].sum())


def batch_gap(cells):
    """Is the information effect the same in the two batches? Independent path draws."""
    other = boot_weights(10001)
    rows = []
    for k in (1, 4):
        for metric in ("output", "loss"):
            effect = {b: ratio(cells[b, "public", k, "N"], metric, weights=w)
                      - ratio(cells[b, "private", k, "N"], metric, weights=w)
                      for b, w in (("batch03", other), ("new", W))}
            rows.append(ci(effect["new"] - effect["batch03"], k=k, metric=metric,
                           batch03=effect["batch03"][0], new=effect["new"][0]))
    return pd.DataFrame(rows)


def path_wins(cells):
    """How many paths favour each side. Loss is per path total."""
    rows = []
    pairs = {"N: K2 vs K1": ((2, "N"), (1, "N")), "K2 neutral vs K1 team": ((2, "N"), (1, "T")),
             "K2 selfish vs K1 team": ((2, "S"), (1, "T")), "K2 selfish vs K4 team": ((2, "S"), (4, "T"))}
    for name, (a, b) in pairs.items():
        for metric, sign in (("output", 1), ("loss", -1)):
            x, y = (cells["new", "public", *key].groupby("path")[metric].sum() for key in (a, b))
            diff = sign * (x - y)
            wins, losses = int((diff > 1e-9).sum()), int((diff < -1e-9).sum())
            rows.append(dict(pair=name, metric=metric, wins=wins, losses=losses, ties=30 - wins - losses,
                             sign_p=binomtest(wins, wins + losses).pvalue))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-theory", action="store_true", help="skip the equilibrium grid (about a minute)")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    df = load()
    cells = by_cell(df)
    assert len(cells) == 19 and all(d.path.nunique() == 30 for d in cells.values())
    bench = benchmarks()
    assert (df.output >= 0).all()
    table, versus = benchmark_table(cells, bench)
    block, dose = blockers(cells)
    results = dict(outcomes=outcomes(cells, bench), benchmarks=table, versus_timer=versus,
                   sensitivity=goal_sensitivity(cells), blockers=block, dose=dose,
                   alignment=alignment(cells), quorum=quorum(cells), retally=retally(cells),
                   forecast=prediction(cells, bench), replication=replication(cells),
                   batch_gap=batch_gap(cells), path_wins=path_wins(cells))
    if not args.no_theory:
        results["rational"] = rational()
    print(f"First best value per round: {V0 * (1 - DELTA):.4f}. States above the grid: "
          f"{sum(max(s) > XMAX for s in df.issues)}")
    for name, t in results.items():
        t.to_csv(OUT / f"{name}.csv", index=False, float_format="%.6f", lineterminator="\n")


if __name__ == "__main__":
    main()
