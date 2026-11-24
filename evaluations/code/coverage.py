"""All-manual coverage@k for multi-manual (cross-echelon) golden questions.

Recall alone can be satisfied by ONE manual: a cross question whose gold spans
the company and the platoon manual scores 0.5 recall with only platoon pages.
coverage@k asks the stricter question the cross-echelon design cares about:
does the top-k contain at least one gold page from EVERY manual in the gold?

No API calls and no retrieval: reads the latest whole-set golden result file
of each mode (golden_ctx_<mode>_*.json, rows carry top_pages / gold_pages).

Run from the project root:
    venv/Scripts/python.exe -m evaluations.code.coverage [--split bat]
"""
import argparse
import json
import os

from config import EVAL_RESULTS_DIR
from evaluations.code.significance import latest_run

MODES = ["vector", "hierarchy", "full", "semantic", "decompose", "semantic_decompose"]


def files_of(pages):
    """'atp3_90x1.pdf:p41' -> 'atp3_90x1.pdf'."""
    return {p.rsplit(":p", 1)[0] for p in pages}


def covered(row):
    """True when every gold manual has >= 1 gold page in the top-k."""
    gold = set(row["gold_pages"])
    hit_files = files_of(p for p in row["top_pages"] if p in gold)
    return files_of(gold) <= hit_files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", help="only questions of this split")
    args = parser.parse_args()

    out = {}
    for mode in MODES:
        run = latest_run(mode)
        if run is None:
            print(f"{mode:<10} (no whole-set run found)")
            continue
        rows = [r for r in run["rows"] if len(files_of(r["gold_pages"])) > 1]
        if args.split:
            rows = [r for r in rows if r.get("split") == args.split]
        by_set = {}
        for r in rows:
            by_set.setdefault(r["set"], []).append(covered(r))
        allc = [c for v in by_set.values() for c in v]
        out[mode] = {s: {"n": len(v), "coverage": round(sum(v) / len(v), 3)}
                     for s, v in sorted(by_set.items())}
        out[mode]["all"] = {"n": len(allc),
                            "coverage": round(sum(allc) / len(allc), 3) if allc else None}
        parts = ", ".join(f"{s} {d['coverage']} (n={d['n']})"
                          for s, d in out[mode].items())
        print(f"{mode:<10} {parts}")

    name = f"coverage{'_' + args.split if args.split else ''}.json"
    with open(os.path.join(EVAL_RESULTS_DIR, name), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"Saved: {os.path.join(EVAL_RESULTS_DIR, name)}")


if __name__ == "__main__":
    main()
