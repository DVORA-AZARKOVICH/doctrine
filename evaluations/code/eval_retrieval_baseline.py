"""Baseline evaluation harness for the Hierarchical RAG.

Measures two things this baseline should be good at, so that a future Graph-RAG
stage can be compared against it:

  1. Retrieval quality (no LLM): for each question, does pure semantic search
     return chunks from the expected chapter and page range?  -> chapter hit,
     page hit, precision@k.
  2. Agent grounding (with LLM): does the agent answer in-corpus questions and
     correctly decline out-of-corpus ones?

Usage (from the project root):
    python -m evaluations.code.eval_retrieval_baseline                 # retrieval metrics only (fast, cheap)
    python -m evaluations.code.eval_retrieval_baseline --with-agent    # also run the Claude agent per question

Results are written to evaluations/results/ as JSON for later comparison.
"""
import os
import json
import argparse
from datetime import datetime, timezone

from dotenv import load_dotenv

from config import EVAL_RESULTS_DIR
from server.rag_agent import DoctrineRetriever

load_dotenv()

# Questions file in evaluations/data.
QUESTIONS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                              "data", "eval_questions.json")
RESULTS_DIR = EVAL_RESULTS_DIR
TOP_K = 5


def load_questions():
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        return json.load(f)


def page_in_range(page, rng):
    if rng is None or page is None:
        return False
    return rng[0] <= page <= rng[1]


def eval_retrieval(retriever, questions):
    """Pure-retrieval metrics: chapter hit, page hit, precision@k."""
    rows = []
    for q in questions:
        if not q["should_answer"]:
            # out-of-corpus: retrieval will still return something; we only note it
            hits = retriever.search_doctrine(q["question"], n_results=TOP_K)
            rows.append({
                "id": q["id"], "language": q["language"], "in_corpus": False,
                "top_breadcrumb": hits[0]["breadcrumb"] if hits else "",
                "top_score": hits[0]["score"] if hits else None,
                "chapter_hit": None, "page_hit": None, "precision_at_k": None,
            })
            continue

        hits = retriever.search_doctrine(q["question"], n_results=TOP_K)
        exp_ch = (q.get("expect_chapter") or "").lower()
        rng = q.get("expect_page_range")

        chapter_hits = [exp_ch in (h["breadcrumb"] or "").lower() for h in hits]
        page_hits = [page_in_range(h["page_number"], rng) for h in hits]

        rows.append({
            "id": q["id"], "language": q["language"], "in_corpus": True,
            "top_breadcrumb": hits[0]["breadcrumb"] if hits else "",
            "top_score": hits[0]["score"] if hits else None,
            "chapter_hit": any(chapter_hits),           # right chapter anywhere in top-k
            "page_hit": any(page_hits),                 # right page range anywhere in top-k
            "precision_at_k": round(sum(chapter_hits) / len(hits), 2) if hits else 0.0,
        })
    return rows


def summarize_retrieval(rows):
    in_corpus = [r for r in rows if r["in_corpus"]]
    n = len(in_corpus) or 1
    chapter_acc = sum(1 for r in in_corpus if r["chapter_hit"]) / n
    page_acc = sum(1 for r in in_corpus if r["page_hit"]) / n
    mean_prec = sum(r["precision_at_k"] for r in in_corpus) / n
    return {
        "n_in_corpus": len(in_corpus),
        "chapter_hit_rate": round(chapter_acc, 3),
        "page_hit_rate": round(page_acc, 3),
        "mean_precision_at_k": round(mean_prec, 3),
    }


# --- crude grounding check for the agent answers ---------------------------
_REFUSAL_MARKERS = [
    "not in the corpus", "not covered", "does not contain", "no information",
    "cannot find", "could not find", "isn't in", "is not in", "not available",
    "לא נמצא", "לא מופיע", "אין מידע", "לא כלול", "לא ניתן למצוא",
]


def looks_like_refusal(answer: str) -> bool:
    low = answer.lower()
    return any(m in low for m in _REFUSAL_MARKERS)


def eval_agent(questions):
    from server.rag_agent import DoctrineAgent
    agent = DoctrineAgent()
    rows = []
    for q in questions:
        print(f"  [agent] {q['id']} ...", flush=True)
        answer = agent.ask(q["question"])
        refused = looks_like_refusal(answer)
        if q["should_answer"]:
            grounded_ok = not refused        # should have answered
        else:
            grounded_ok = refused            # should have declined
        rows.append({
            "id": q["id"], "should_answer": q["should_answer"],
            "refused": refused, "grounded_ok": grounded_ok,
            "answer_preview": answer[:400],
        })
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-agent", action="store_true",
                        help="Also run the Claude agent (slower, uses API credits).")
    args = parser.parse_args()

    os.makedirs(RESULTS_DIR, exist_ok=True)
    questions = load_questions()
    retriever = DoctrineRetriever()

    print(f"Retrieval eval on {len(questions)} questions (top_k={TOP_K})...\n")
    ret_rows = eval_retrieval(retriever, questions)
    ret_summary = summarize_retrieval(ret_rows)

    print("=== Retrieval per-question ===")
    for r in ret_rows:
        tag = "OOC" if not r["in_corpus"] else (
            f"ch={'Y' if r['chapter_hit'] else 'N'} "
            f"pg={'Y' if r['page_hit'] else 'N'} "
            f"p@k={r['precision_at_k']}"
        )
        print(f"  {r['id']:<28} [{r['language']}] {tag}")
    print("\n=== Retrieval summary ===")
    for k, v in ret_summary.items():
        print(f"  {k}: {v}")

    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "top_k": TOP_K,
        "retrieval": {"summary": ret_summary, "rows": ret_rows},
    }

    if args.with_agent:
        print("\n=== Agent grounding eval ===")
        agent_rows = eval_agent(questions)
        grounded = sum(1 for r in agent_rows if r["grounded_ok"])
        agent_summary = {
            "n": len(agent_rows),
            "grounded_ok": grounded,
            "grounded_rate": round(grounded / (len(agent_rows) or 1), 3),
        }
        for r in agent_rows:
            print(f"  {r['id']:<28} grounded_ok={r['grounded_ok']} "
                  f"refused={r['refused']}")
        print("\n=== Agent summary ===")
        for k, v in agent_summary.items():
            print(f"  {k}: {v}")
        result["agent"] = {"summary": agent_summary, "rows": agent_rows}

    # timestamp without ':' for a valid Windows filename
    stamp = result["timestamp"].replace(":", "-").split(".")[0]
    out_path = os.path.join(RESULTS_DIR, f"baseline_{stamp}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
