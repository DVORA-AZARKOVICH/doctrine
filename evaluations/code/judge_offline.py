"""Offline answer-quality judging, done by Claude Code subagents instead of the
Anthropic API (same prompts/schema, so results slot into the normal pipeline).

The API runner (eval_answer_quality.py) does two LLM calls per question: the
ANSWERING agent (DoctrineAgent, Opus 4.8, tools) and the JUDGE (Opus 4.8). This
script lets Claude Code subagents play both roles with the SAME system prompts
(server.rag_agent.SYSTEM_PROMPT, answer_quality_judge.JUDGE_SYSTEM) and the SAME
judge schema (schemas.JudgeVerdict), writing into judge_<mode>_checkpoint.jsonl
so the standard summary/report code reads them unchanged.

Phases (run from the project root):

  --prep-answers --mode MODE
      For each question write <scratch>/answer_in/<id>.json:
      {id, question, should_answer, set, language, system_prompt}. A subagent
      answers each using the retrieval tools (via `retrieve.py` below) and
      writes <scratch>/answer_out/<id>.json {answer, retrieved:[chunk texts]}.

  --prep-judge --mode MODE
      For each answered question write <scratch>/judge_in/<id>.json:
      {id, judge_system, user_message, should_answer, set, language,
       answer_words}. A subagent scores each and writes
      <scratch>/judge_out/<id>.json matching JudgeVerdict.

  --collect --mode MODE
      Validate judge_out against the schema and append rows to
      judge_<mode>_checkpoint.jsonl (the resume file the API runner also uses);
      then run `eval_answer_quality --mode MODE` with no new API calls to emit
      the summary + judge_<tag>_<mode>_<stamp>.json.

MODE is one of vector / hierarchy / full / semantic / decompose /
semantic_decompose, applied to the retriever exactly as the golden eval does,
so the chunks a subagent sees match that configuration.

The retrieval helper the answering subagent calls (no API):
    venv/Scripts/python.exe -m evaluations.code.judge_offline retrieve \\
        --mode MODE --tool search_doctrine --query "..." [--echelon ...] ...
prints JSON, the same shape the real tools return.
"""
import argparse
import json
import os

from dotenv import load_dotenv

from config import EVAL_RESULTS_DIR, ROOT
from evaluations.code.answer_quality_judge import JUDGE_SYSTEM, AnswerQualityPromptBuilder
from preprocessing.schemas import JudgeVerdict

load_dotenv()

QUESTIONS_PATH = os.path.join(ROOT, "evaluations", "data", "eval_questions.json")
SCRATCH = os.path.join(ROOT, "cache", "judge_offline")
MODES = ["vector", "hierarchy", "full", "semantic", "decompose", "semantic_decompose"]


def configure(retriever, mode):
    """Apply a mode to the retriever, exactly as eval_retrieval_golden does."""
    if mode == "vector":
        retriever.graph = None
        return
    if retriever.graph is None:
        raise SystemExit(f"--mode {mode} needs Neo4j, which is unreachable")
    retriever.graph.use_entities = mode == "full"
    retriever.decompose_route = mode in ("decompose", "semantic_decompose")
    if mode in ("semantic", "semantic_decompose"):
        if retriever.headings is None:
            raise SystemExit("semantic modes need the heading index")
        retriever.heading_route = "augment"
    else:
        retriever.heading_route = "lexical"


def load_questions():
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        return json.load(f)


def _d(mode, name):
    d = os.path.join(SCRATCH, mode, name)
    os.makedirs(d, exist_ok=True)
    return d


def prep_answers(mode):
    from server.rag_agent import SYSTEM_PROMPT
    out = _d(mode, "answer_in")
    for q in load_questions():
        with open(os.path.join(out, q["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump({"id": q["id"], "question": q["question"],
                       "should_answer": q["should_answer"], "set": q.get("set", ""),
                       "language": q["language"], "system_prompt": SYSTEM_PROMPT},
                      f, ensure_ascii=False, indent=1)
    print(f"wrote {len(load_questions())} answer-input files to {out}")
    print(f"answer-output dir: {_d(mode, 'answer_out')}")


def prep_judge(mode):
    ans_dir = _d(mode, "answer_out")
    out = _d(mode, "judge_in")
    n = 0
    for q in load_questions():
        ap = os.path.join(ans_dir, q["id"] + ".json")
        if not os.path.exists(ap):
            print(f"  ! missing answer for {q['id']}")
            continue
        a = json.load(open(ap, encoding="utf-8"))
        user_message = AnswerQualityPromptBuilder.build(
            q["question"], a["answer"], a["retrieved"], q["should_answer"])
        with open(os.path.join(out, q["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump({"id": q["id"], "judge_system": JUDGE_SYSTEM,
                       "user_message": user_message, "should_answer": q["should_answer"],
                       "set": q.get("set", ""), "language": q["language"],
                       "answer_words": len(a["answer"].split()),
                       "answer_preview": a["answer"][:300]}, f, ensure_ascii=False, indent=1)
        n += 1
    print(f"wrote {n} judge-input files to {out}")
    print(f"judge-output dir: {_d(mode, 'judge_out')}")


def collect(mode):
    jin, jout = _d(mode, "judge_in"), _d(mode, "judge_out")
    ckpt = os.path.join(EVAL_RESULTS_DIR, f"judge_{mode}_checkpoint.jsonl")
    rows, missing, bad = [], [], []
    for q in load_questions():
        op = os.path.join(jout, q["id"] + ".json")
        ip = os.path.join(jin, q["id"] + ".json")
        if not os.path.exists(op):
            if os.path.exists(ip):
                missing.append(q["id"])
            continue
        meta = json.load(open(ip, encoding="utf-8"))
        try:
            v = JudgeVerdict.model_validate(json.load(open(op, encoding="utf-8")))
        except Exception as e:  # noqa: BLE001
            bad.append((q["id"], str(e)[:80]))
            continue
        rows.append({"id": q["id"], "set": meta["set"], "language": meta["language"],
                     "should_answer": meta["should_answer"],
                     "faithfulness": v.faithfulness, "faithfulness_reason": v.faithfulness_reason,
                     "completeness": v.completeness, "completeness_reason": v.completeness_reason,
                     "grounding_correct": v.grounding_correct, "grounding_reason": v.grounding_reason,
                     "echelon_attribution_correct": v.echelon_attribution_correct,
                     "echelon_attribution_reason": v.echelon_attribution_reason,
                     "answer_preview": meta.get("answer_preview", ""),
                     "answer_words": meta.get("answer_words", 0)})
    os.makedirs(EVAL_RESULTS_DIR, exist_ok=True)
    with open(ckpt, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows to {ckpt}")
    if missing:
        print(f"  missing judge outputs: {len(missing)} -> {missing[:8]}")
    if bad:
        print(f"  invalid: {bad}")
    print(f"Now run (no API calls; it resumes from the checkpoint):\n"
          f"  venv/Scripts/python.exe -m evaluations.code.eval_answer_quality --mode {mode}")


def retrieve(args):
    """A retrieval tool call for the answering subagent — no LLM, same output
    shape as the real agent tools."""
    from server.rag_agent import _get_retriever
    r = _get_retriever()
    configure(r, args.mode)
    if args.tool == "search_doctrine":
        hits = r.search_doctrine(args.query, branch=args.branch or None,
                                 echelon=args.echelon or None, chapter=args.chapter or None,
                                 source=args.source or None, content_type=args.content_type or None,
                                 n_results=args.n)
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    elif args.tool == "search_echelon_hierarchy":
        print(json.dumps(r.search_echelon_hierarchy(args.query, args.echelon or "battalion",
              n_per_echelon=args.n), ensure_ascii=False, indent=2))
    elif args.tool == "trace_echelon":
        print(json.dumps(r.trace_echelon(args.query, args.echelon or None),
                         ensure_ascii=False, indent=2))
    elif args.tool == "browse_hierarchy":
        print(r.browse_hierarchy(args.source or None, args.chapter or None))
    elif args.tool == "get_section":
        print(r.get_section(args.source, args.chapter, args.query or None))
    elif args.tool == "list_documents":
        print(json.dumps(r.list_documents(), ensure_ascii=False, indent=2))
    elif args.tool == "list_battle_drills":
        print(json.dumps(r.list_battle_drills(args.source or None), ensure_ascii=False, indent=2))
    else:
        raise SystemExit(f"unknown tool {args.tool}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=["prep-answers", "prep-judge", "collect", "retrieve"])
    p.add_argument("--mode", choices=MODES, default="full")
    p.add_argument("--tool")
    p.add_argument("--query", default="")
    p.add_argument("--branch", default="")
    p.add_argument("--echelon", default="")
    p.add_argument("--chapter", default="")
    p.add_argument("--source", default="")
    p.add_argument("--content-type", dest="content_type", default="")
    p.add_argument("--n", type=int, default=5)
    args = p.parse_args()
    if args.phase == "prep-answers":
        prep_answers(args.mode)
    elif args.phase == "prep-judge":
        prep_judge(args.mode)
    elif args.phase == "collect":
        collect(args.mode)
    else:
        retrieve(args)


if __name__ == "__main__":
    main()
