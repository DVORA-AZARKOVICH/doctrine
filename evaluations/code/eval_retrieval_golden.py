"""Golden-set retrieval evaluation — the real research baseline.

The chapter/page-hit metric in eval_retrieval_baseline.py is coarse: it only asks whether the right
chapter appeared anywhere in top-k. That understates techniques (like Contextual
Retrieval) whose value is RECALL — finding relevant passages that are ambiguous
in isolation. This harness measures standard IR metrics against a golden set
where each question declares the pages that actually contain the answer:

  * recall@k   — fraction of the question's gold pages that appear in top-k
  * precision@k— fraction of top-k hits that land on a gold page
  * MRR        — 1/rank of the first relevant hit (how high the best answer ranks)
  * hit@1      — was the very top result relevant

Gold relevance is DOCUMENT-AWARE: a hit counts only if (source_file, page) is
gold. With 2+ documents in the corpus, page numbers alone collide (p.44 exists in
both manuals). A question declares either `gold_pages` (+ optional `gold_doc`,
default the Tank Platoon manual, for the original single-doc questions) or
`gold`: [{"file": ..., "pages": [...]}, ...] for multi-document questions.
Each question has a `set` (platoon / company / cross) for per-set summaries.

Run from the project root:
    python -m evaluations.code.eval_retrieval_golden                    # full graph, k=5
    python -m evaluations.code.eval_retrieval_golden --mode vector      # Stage 1 (no graph)
    python -m evaluations.code.eval_retrieval_golden --mode hierarchy   # graph w/o entities

Results go to evaluations/results/golden_*.json for before/after comparison (e.g.
contextual vs non-contextual embeddings).
"""
import os
import json
import argparse
from datetime import datetime, timezone

from dotenv import load_dotenv

from config import EVAL_RESULTS_DIR
from server.rag_agent import DoctrineRetriever

load_dotenv()

GOLDEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "data", "eval_golden.json")


def load_golden():
    with open(GOLDEN_PATH, encoding="utf-8") as f:
        return json.load(f)


DEFAULT_GOLD_DOC = "atp3-20-15.pdf"


def gold_set(q):
    """{(source_file, page)} for a question, in either golden format."""
    if "gold" in q:
        return {(g["file"], p) for g in q["gold"] for p in g["pages"]}
    doc = q.get("gold_doc", DEFAULT_GOLD_DOC)
    return {(doc, p) for p in q["gold_pages"]}


def evaluate(retriever, questions, k):
    rows = []
    for q in questions:
        gold = gold_set(q)
        hits = retriever.search_doctrine(q["question"], n_results=k)
        pages = [(h["source_file"], h["page_number"]) for h in hits]

        # relevance = the hit's page is one of the gold pages
        rel = [p in gold for p in pages]

        # recall@k: how many distinct gold pages did we surface?
        found_gold = {p for p in pages if p in gold}
        recall = len(found_gold) / len(gold) if gold else 0.0

        precision = sum(rel) / len(hits) if hits else 0.0

        # MRR: reciprocal rank of the first relevant hit
        rr = 0.0
        for i, r in enumerate(rel, 1):
            if r:
                rr = 1.0 / i
                break

        rows.append({
            "id": q["id"], "language": q["language"],
            "set": q.get("set", "platoon"),
            "split": q.get("split", "dev"),
            "recall_at_k": round(recall, 3),
            "precision_at_k": round(precision, 3),
            "reciprocal_rank": round(rr, 3),
            "hit_at_1": bool(rel[0]) if rel else False,
            "top_pages": [f"{f}:p{p}" for f, p in pages],
            "gold_pages": [f"{f}:p{p}" for f, p in sorted(gold)],
        })
    return rows


def summarize(rows):
    n = len(rows) or 1
    return {
        "n": len(rows),
        "mean_recall_at_k": round(sum(r["recall_at_k"] for r in rows) / n, 3),
        "mean_precision_at_k": round(sum(r["precision_at_k"] for r in rows) / n, 3),
        "MRR": round(sum(r["reciprocal_rank"] for r in rows) / n, 3),
        "hit_at_1_rate": round(sum(1 for r in rows if r["hit_at_1"]) / n, 3),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=5, help="top-k to evaluate")
    parser.add_argument("--mode", choices=["full", "hierarchy", "vector"],
                        default="full",
                        help="full = graph incl. Claude entities; hierarchy = "
                             "graph without the entity route; vector = Stage 1")
    args = parser.parse_args()

    os.makedirs(EVAL_RESULTS_DIR, exist_ok=True)
    questions = load_golden()
    retriever = DoctrineRetriever()
    if args.mode == "vector":
        retriever.graph = None
    elif retriever.graph is None:
        raise SystemExit(f"--mode {args.mode} needs Neo4j, which is unreachable")
    elif args.mode == "hierarchy":
        retriever.graph.use_entities = False

    # Is the active store contextual? (for labeling the result file)
    sample = retriever.collection.get(limit=1, include=["metadatas"])
    contextual = bool(sample["metadatas"] and
                      sample["metadatas"][0].get("contextual"))

    print(f"Golden eval on {len(questions)} questions "
          f"(k={args.k}, contextual store={contextual})\n")
    rows = evaluate(retriever, questions, args.k)
    summary = summarize(rows)
    by_set = {s: summarize([r for r in rows if r["set"] == s])
              for s in sorted({r["set"] for r in rows})}
    by_split = {s: summarize([r for r in rows if r["split"] == s])
                for s in sorted({r["split"] for r in rows})}

    print("=== Per-question ===")
    for r in rows:
        print(f"  {r['id']:<28} [{r['language']}] "
              f"{r['set']:<8} recall={r['recall_at_k']:<5} "
              f"MRR-rr={r['reciprocal_rank']:<5} "
              f"hit@1={'Y' if r['hit_at_1'] else 'N'}")
    print("\n=== Summary ===")
    for key, val in summary.items():
        print(f"  {key}: {val}")
    for name, sm in by_set.items():
        print(f"  [{name}] " + ", ".join(f"{k}={v}" for k, v in sm.items()))
    for name, sm in by_split.items():
        print(f"  <{name}> " + ", ".join(f"{k}={v}" for k, v in sm.items()))

    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "k": args.k,
        "mode": args.mode,
        "contextual_store": contextual,
        "summary": summary,
        "summary_by_set": by_set,
        "summary_by_split": by_split,
        "rows": rows,
    }
    tag = "ctx" if contextual else "plain"
    stamp = result["timestamp"].replace(":", "-").split(".")[0]
    out_path = os.path.join(EVAL_RESULTS_DIR, f"golden_{tag}_{args.mode}_{stamp}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
