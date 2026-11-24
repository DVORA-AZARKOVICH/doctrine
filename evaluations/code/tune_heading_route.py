"""Stage 2.5 tuning sweep for the semantic heading route — DEV SPLIT ONLY.

Runs the grid pre-registered in design/stage2_5_semantic_routing.md
(route x m x tau, hierarchy mode, k=5) on the dev questions and picks the
winner by the pre-registered rule: highest mean recall@5; ties -> higher tau,
then smaller m, then 'replace'. Heldout and test questions are never
retrieved here. Query embeddings are cached, so the sweep costs one OpenAI
embedding call per dev question. No Claude calls.

Run from the project root:
    python -m evaluations.code.tune_heading_route
"""
import os
import json
import functools
import itertools
from datetime import datetime, timezone

from dotenv import load_dotenv

from config import EVAL_RESULTS_DIR
from server.rag_agent import DoctrineRetriever
from evaluations.code.eval_retrieval_golden import load_golden, evaluate, summarize

load_dotenv()

ROUTES = ["replace", "augment"]
TOP_M = [1, 2, 3]
MIN_SIM = [0.30, 0.35, 0.40, 0.45, 0.50]


def main():
    dev = [q for q in load_golden() if q.get("split", "dev") == "dev"]
    retriever = DoctrineRetriever()
    if retriever.graph is None or retriever.headings is None:
        raise SystemExit("needs Neo4j and the heading index")
    retriever.graph.use_entities = False

    retriever._embed = functools.lru_cache(maxsize=None)(retriever._embed)

    retriever.heading_route = "lexical"
    baseline = summarize(evaluate(retriever, dev, 5))
    print(f"dev n={len(dev)}  lexical hierarchy recall@5={baseline['mean_recall_at_k']}")

    grid = []
    for route, m, tau in itertools.product(ROUTES, TOP_M, MIN_SIM):
        retriever.heading_route, retriever.heading_top_m, retriever.heading_min_sim = route, m, tau
        s = summarize(evaluate(retriever, dev, 5))
        grid.append({"route": route, "m": m, "tau": tau, **s})
        print(f"  {route:<8} m={m} tau={tau:.2f}  recall@5={s['mean_recall_at_k']:.3f}  "
              f"MRR={s['MRR']:.3f}")

    best = max(grid, key=lambda g: (g["mean_recall_at_k"], g["tau"], -g["m"],
                                    g["route"] == "replace"))
    print(f"\nSelected (pre-registered rule): route={best['route']} m={best['m']} "
          f"tau={best['tau']}  dev recall@5={best['mean_recall_at_k']}")

    stamp = datetime.now(timezone.utc).isoformat().replace(":", "-").split(".")[0]
    out = os.path.join(EVAL_RESULTS_DIR, f"tune_heading_route_dev_{stamp}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"split": "dev", "n": len(dev), "lexical_baseline": baseline,
                   "grid": grid, "selected": best}, f, indent=2)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
