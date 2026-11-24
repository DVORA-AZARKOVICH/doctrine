"""End-to-end answer-quality evaluation with an LLM judge.

For each question in eval_questions.json:
  1. Run the agent (it retrieves + answers).
  2. Hand the question, answer, and the agent's actual retrieved chunks to the
     judge (Opus 4.8), which scores faithfulness, completeness, and grounding.

This measures the quality of the final answer — the thing retrieval metrics
can't see — and gives a per-answer, judgeable score that future changes
(contextual embeddings, Graph RAG) can be compared against.

Run from the project root (uses API credits — one agent call + one judge call
per question):
    python -m evaluations.code.eval_answer_quality
    python -m evaluations.code.eval_answer_quality --limit 3      # quick smoke test on first 3
    python -m evaluations.code.eval_answer_quality --mode vector  # Stage 1 (no graph)
    python -m evaluations.code.eval_answer_quality --set company --set cross

Each question has a `set` (platoon / company / cross / out_of_corpus); the
summary is reported overall and per set.
"""
import os
import json
import argparse
from datetime import datetime, timezone

from dotenv import load_dotenv

from config import EVAL_RESULTS_DIR
from server.rag_agent import DoctrineAgent, _get_retriever
from evaluations.code.answer_quality_judge import DoctrineJudge

load_dotenv()

QUESTIONS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                              "data", "eval_questions.json")


def load_questions():
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        return json.load(f)


def summarize(rows):
    """Faithfulness/completeness averaged over in-corpus questions, grounding
    rate over all."""
    in_corpus = [r for r in rows if r["should_answer"]]
    n_ic = len(in_corpus) or 1
    n_all = len(rows) or 1
    cross = [r for r in rows if r.get("set", "").startswith("cross")]
    return {
        "n": len(rows),
        "n_in_corpus": len(in_corpus),
        "mean_faithfulness": round(
            sum(r["faithfulness"] for r in in_corpus) / n_ic, 2),
        "mean_completeness": round(
            sum(r["completeness"] for r in in_corpus) / n_ic, 2),
        "grounding_correct_rate": round(
            sum(1 for r in rows if r["grounding_correct"]) / n_all, 3),
        "echelon_attribution_rate": round(
            sum(1 for r in cross if r.get("echelon_attribution_correct", True))
            / (len(cross) or 1), 3) if cross else None,
        "median_answer_words": sorted(r.get("answer_words", 0) for r in rows)[len(rows) // 2]
            if rows else 0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0,
                        help="Judge only the first N questions (0 = all).")
    parser.add_argument("--mode", choices=["full", "hierarchy", "vector"],
                        default="full",
                        help="full = graph incl. Claude entities; hierarchy = "
                             "graph without the entity route; vector = Stage 1")
    parser.add_argument("--set", action="append", dest="sets",
                        help="only questions of this set (repeatable)")
    args = parser.parse_args()

    os.makedirs(EVAL_RESULTS_DIR, exist_ok=True)
    questions = load_questions()
    if args.sets:
        questions = [q for q in questions if q.get("set") in args.sets]
    if args.limit:
        questions = questions[:args.limit]

    agent = DoctrineAgent()
    judge = DoctrineJudge()
    retriever = _get_retriever()
    if args.mode == "vector":
        retriever.graph = None
    elif retriever.graph is None:
        raise SystemExit(f"--mode {args.mode} needs Neo4j, which is unreachable")
    elif args.mode == "hierarchy":
        retriever.graph.use_entities = False

    # Checkpoint: every judged row is appended as it completes, so a run that
    # dies mid-way (e.g. API credit runs out) resumes where it stopped instead
    # of re-paying for the questions already judged. Deleted on success.
    ckpt_path = os.path.join(EVAL_RESULTS_DIR, f"judge_{args.mode}_checkpoint.jsonl")
    done = {}
    if os.path.exists(ckpt_path):
        with open(ckpt_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    row = json.loads(line)
                    done[row["id"]] = row
        print(f"Resuming: {len(done)} questions already judged ({ckpt_path})")

    rows = []
    for q in questions:
        if q["id"] in done:
            rows.append(done[q["id"]])
            continue
        print(f"[{q['id']}] answering + judging ...", flush=True)
        result = agent.ask_with_sources(q["question"])
        verdict = judge.judge(
            question=q["question"],
            answer=result["answer"],
            retrieved=result["retrieved"],
            expected_in_corpus=q["should_answer"],
        )
        rows.append({
            "id": q["id"],
            "set": q.get("set", ""),
            "language": q["language"],
            "should_answer": q["should_answer"],
            **verdict,
            "answer_preview": result["answer"][:300],
            "answer_words": len(result["answer"].split()),
        })
        with open(ckpt_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rows[-1], ensure_ascii=False) + "\n")
        print(f"    faithfulness={verdict['faithfulness']} "
              f"completeness={verdict['completeness']} "
              f"grounding_ok={verdict['grounding_correct']}")

    summary = summarize(rows)
    by_set = {s: summarize([r for r in rows if r["set"] == s])
              for s in sorted({r["set"] for r in rows})}

    print("\n=== Judge summary ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    for name, sm in by_set.items():
        print(f"  [{name}] " + ", ".join(f"{k}={v}" for k, v in sm.items()))

    # Contextual store? (label the file)
    contextual = bool(
        agent.__class__ and
        DoctrineAgent  # placeholder; read from retriever below
    )
    try:
        s = _get_retriever().collection.get(limit=1, include=["metadatas"])
        contextual = bool(s["metadatas"] and s["metadatas"][0].get("contextual"))
    except Exception:
        contextual = False

    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "judge_model": judge.client and "claude-opus-4-8",
        "contextual_store": contextual,
        "mode": args.mode,
        "summary": summary,
        "summary_by_set": by_set,
        "rows": rows,
    }
    tag = "ctx" if contextual else "plain"
    stamp = result["timestamp"].replace(":", "-").split(".")[0]
    out_path = os.path.join(EVAL_RESULTS_DIR, f"judge_{tag}_{args.mode}_{stamp}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\nSaved: {out_path}")
    if os.path.exists(ckpt_path):
        os.remove(ckpt_path)


if __name__ == "__main__":
    main()
