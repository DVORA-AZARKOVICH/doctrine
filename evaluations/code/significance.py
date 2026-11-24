"""Statistical significance for golden-retrieval comparisons.

The golden runs give one score per question per configuration (vector /
hierarchy / full). Because every configuration answers the SAME questions, the
right tests are paired:

  * 95% bootstrap CI of each configuration's mean (resample questions).
  * Paired bootstrap CI of the difference B − A.
  * Paired sign-flip permutation test on the per-question differences
    (two-sided p-value) — exact-in-spirit, no normality assumption.

No API calls; reads the latest golden_ctx_<mode>_*.json result files.

Run from the project root:
    python -m evaluations.code.significance
    python -m evaluations.code.significance --metric reciprocal_rank
"""
import os
import json
import glob
import random
import argparse

from config import EVAL_RESULTS_DIR

MODES = ["vector", "hierarchy", "full", "semantic", "decompose", "semantic_decompose"]
# Stage 3 ablation pairs (decompose = hierarchy + DECOMPOSES_INTO route,
# semantic_decompose = semantic + DECOMPOSES_INTO route) are compared only
# when those runs exist.
PAIRS = [("vector", "hierarchy"), ("vector", "full"), ("hierarchy", "full"),
         ("vector", "semantic"), ("hierarchy", "semantic"),
         ("hierarchy", "decompose"), ("semantic", "semantic_decompose")]


def latest_run(mode):
    """Newest run of `mode` over the WHOLE golden set. Split-only runs (the dev
    tuning sweep writes golden_ctx_<mode>_dev_*.json) are skipped, so a tuning
    run is never compared as if it were the final evaluation."""
    runs = []
    for path in glob.glob(os.path.join(EVAL_RESULTS_DIR, f"golden_ctx_{mode}_*.json")):
        with open(path, encoding="utf-8") as f:
            run = json.load(f)
        if run.get("mode") == mode and not run.get("split"):
            runs.append((os.path.getmtime(path), run))
    return max(runs, key=lambda r: r[0])[1] if runs else None


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def bootstrap_ci(xs, rng, n_boot, alpha=0.05):
    n = len(xs)
    means = sorted(mean([xs[rng.randrange(n)] for _ in range(n)]) for _ in range(n_boot))
    return means[int(n_boot * alpha / 2)], means[int(n_boot * (1 - alpha / 2)) - 1]


def sign_flip_p(diffs, rng, n_perm):
    """Two-sided paired permutation test: under H0 each difference's sign is
    exchangeable, so randomly flip signs and count |mean| >= observed."""
    observed = abs(mean(diffs))
    if observed == 0:
        return 1.0
    hits = sum(
        1 for _ in range(n_perm)
        if abs(mean([d if rng.random() < 0.5 else -d for d in diffs])) >= observed - 1e-12
    )
    return (hits + 1) / (n_perm + 1)


def compare(runs, metric, sets, rng, n_boot, n_perm, split=None):
    by_mode = {m: {r["id"]: r for r in runs[m]["rows"]} for m in runs}
    ids = sorted(set.intersection(*(set(v) for v in by_mode.values())))
    if split:
        ids = [i for i in ids if by_mode["vector"][i].get("split", "dev") == split]
    if sets:
        ids = [i for i in ids if by_mode["vector"][i].get("set") in sets]
    label = ("+".join(sets) if sets else "all") + (f" [{split}]" if split else "")
    print(f"\n=== {metric} · {label} (n={len(ids)}) ===")
    for m in runs:
        xs = [float(by_mode[m][i][metric]) for i in ids]
        lo, hi = bootstrap_ci(xs, rng, n_boot)
        print(f"  {m:<10} mean={mean(xs):.3f}  95% CI [{lo:.3f}, {hi:.3f}]")
    out = []
    for a, b in PAIRS:
        if a not in runs or b not in runs:
            continue
        diffs = [float(by_mode[b][i][metric]) - float(by_mode[a][i][metric]) for i in ids]
        lo, hi = bootstrap_ci(diffs, rng, n_boot)
        p = sign_flip_p(diffs, rng, n_perm)
        wins = sum(1 for d in diffs if d > 0)
        losses = sum(1 for d in diffs if d < 0)
        print(f"  {b} − {a}: Δ={mean(diffs):+.3f}  95% CI [{lo:+.3f}, {hi:+.3f}]  "
              f"p={p:.4f}  (better on {wins}, worse on {losses}, tied {len(ids) - wins - losses})")
        out.append({"a": a, "b": b, "set": label, "n": len(ids), "delta": round(mean(diffs), 4),
                    "ci": [round(lo, 4), round(hi, 4)], "p": round(p, 4),
                    "wins": wins, "losses": losses})
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metric", default="recall_at_k",
                        choices=["recall_at_k", "precision_at_k", "reciprocal_rank"])
    parser.add_argument("--boot", type=int, default=10000)
    parser.add_argument("--perm", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--split", choices=["dev", "heldout", "test", "bat", "avn"],
                        help="only questions of this split (heldout = written after the search fixes; test = written before Stage 2.5 code)")
    args = parser.parse_args()

    runs = {m: r for m in MODES if (r := latest_run(m))}
    if "vector" not in runs or len(runs) < 2:
        raise SystemExit("Need golden runs for vector and at least one graph mode.")
    rng = random.Random(args.seed)
    results = []
    present = {r["set"] for run in runs.values() for r in run["rows"]}
    for sets in ([], ["platoon"], ["company"], ["cross"], ["battalion"], ["cross_bat"],
                 ["aviation"], ["cross_avn"]):
        if sets and sets[0] not in present:
            continue
        results += compare(runs, args.metric, sets, rng, args.boot, args.perm, args.split)

    out_path = os.path.join(EVAL_RESULTS_DIR, f"significance_{args.metric}{'_' + args.split if args.split else ''}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"metric": args.metric, "seed": args.seed,
                   "runs": {m: runs[m]["timestamp"] for m in runs},
                   "comparisons": results}, f, indent=2)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
