"""Offline comparison of neutral public PC+PP votes with identical two-stage estimation."""
import estimate_formal_alpha as est
import numpy as np
import pandas as pd
import json
from concurrent.futures import ProcessPoolExecutor


def data():
    rows = []
    for batch, directory, offset in [
        ("batch03", "phase1_6_batch03_luna_en_v1", 0),
        ("current", "or4ai_formal_public_v1", 30),
    ]:
        for rule, k in [("PC", 1), ("PP", 4)]:
            for e in range(30):
                path = est.ROOT / "data/raw" / directory / (rule + "-public") / "en_v1" / f"ep{e:04d}.jsonl"
                with path.open(encoding="utf-8") as f:
                    for row in map(json.loads, f):
                        if row["type"] != "call" or not row["action_valid"]:
                            continue
                        xs = row["issues"].copy()
                        own = xs.pop(row["member"])
                        rows.append([batch, k, offset + e, row["tau"], own, *sorted(xs),
                                     int(row["action"] == "COORDINATE")])
    return pd.DataFrame(rows, columns="goal k path tau own x1 x2 x3 vote".split())


def prepare(frame):
    global fit
    # Each batch is its own neutral group, with separate future behavior models.
    est.GOALS = ("batch03", "current")
    fit = est.Fit(frame, 60)


def refit(weights):
    res = fit.estimate(weights, (1, 4), mode="own")
    a, b = (res[g]["alpha"] for g in est.GOALS)
    return a, b, b - a


if __name__ == "__main__":
    frame = data()
    prepare(frame)
    point = refit(np.ones(60))
    print(frame.groupby("goal").size(), point, flush=True)
    rng = np.random.default_rng(628)
    # Seed namespaces differ; draw paths independently across batches and jointly within batch.
    counts = rng.multinomial(30, np.ones(30)/30, size=(400, 2)).reshape(400, 60)
    with ProcessPoolExecutor(max_workers=4, initializer=prepare, initargs=(frame,)) as pool:
        draws = np.array(list(pool.map(refit, counts, chunksize=5)))
    summary = pd.DataFrame({"alpha_or_difference": point,
                            "lower": np.nanpercentile(draws, 2.5, axis=0),
                            "upper": np.nanpercentile(draws, 97.5, axis=0),
                            "valid": np.isfinite(draws).sum(0)},
                           index=["batch03_public_N", "current_public_N", "current_minus_batch03"])
    print(summary)
    summary.to_csv(est.ROOT / "results/or4ai_formal_public_v1/neutral_matched.csv")
