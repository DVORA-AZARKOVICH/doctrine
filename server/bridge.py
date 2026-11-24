"""Session bridge: questions from the web UI answered by an interactive Claude
Code session instead of the API agent (no API credit; the session's own usage).

Flow:
    UI -> POST /api/session-ask -> bridge/inbox/<id>.json
    the session sees the file, runs this CLI:
        search / graph  -> retrieval runs here, events appended to
                           bridge/outbox/<id>.jsonl, results printed for the session
        answer          -> the session's written answer + `done`
    /api/session-ask tails the outbox and streams it to the UI as SSE.

The outbox uses the /api/ask event shapes (tool_call, tool_result, token, done,
error), so every UI view works unchanged. Answers written this way are NOT the
measured research agent (different prompt and tool policy): demo use only.

CLI (project root):
    python -m server.bridge pending
    python -m server.bridge show <id>
    python -m server.bridge search <id> "<query>" [--scope company] [--echelon platoon] [-n 5]
    python -m server.bridge graph <id> "<entity>"
    python -m server.bridge answer <id> <markdown-file>
    python -m server.bridge fail <id> "<message>"
"""
import argparse
import json
import os
import sys
import time
import uuid
from typing import Dict, List, Optional

BRIDGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bridge")
INBOX = os.path.join(BRIDGE_DIR, "inbox")
OUTBOX = os.path.join(BRIDGE_DIR, "outbox")
DONE = os.path.join(INBOX, "done")


def _ensure_dirs():
    for d in (INBOX, OUTBOX, DONE):
        os.makedirs(d, exist_ok=True)


def outbox_path(qid: str) -> str:
    return os.path.join(OUTBOX, f"{qid}.jsonl")


# -- server side -------------------------------------------------------------

def enqueue(question: str, scope: Optional[str]) -> str:
    """Write a question for the session; returns its id."""
    _ensure_dirs()
    qid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    tmp = os.path.join(INBOX, f".{qid}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"id": qid, "question": question, "scope": scope,
                   "created": time.strftime("%Y-%m-%dT%H:%M:%S")}, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(INBOX, f"{qid}.json"))  # atomic: never seen half-written
    return qid


def read_events(qid: str, offset: int):
    """New complete events in the outbox after byte ``offset`` -> (events, offset)."""
    path = outbox_path(qid)
    if not os.path.exists(path):
        return [], offset
    with open(path, "rb") as f:
        f.seek(offset)
        chunk = f.read()
    end = chunk.rfind(b"\n")
    if end == -1:
        return [], offset
    lines = chunk[:end].decode("utf-8").splitlines()
    return [json.loads(l) for l in lines if l.strip()], offset + end + 1


# -- session side ------------------------------------------------------------

def _append(qid: str, event: Dict):
    _ensure_dirs()
    with open(outbox_path(qid), "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def _next_step_id(qid: str) -> str:
    events, _ = read_events(qid, 0)
    return f"s{sum(1 for e in events if e.get('type') == 'tool_call') + 1}"


def _load(qid: str) -> Dict:
    for d in (INBOX, DONE):
        p = os.path.join(d, f"{qid}.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    sys.exit(f"no question with id {qid}")


def _run_tool(qid: str, tool: str, tool_input: Dict, run):
    sid = _next_step_id(qid)
    _append(qid, {"type": "tool_call", "id": sid, "tool": tool, "input": tool_input})
    data = run()
    _append(qid, {"type": "tool_result", "id": sid, "data": data,
                  "content": json.dumps(data, ensure_ascii=False)})
    return data


def _print_hits(hits: List[Dict], label: str = ""):
    if label:
        print(f"## {label}")
    for i, h in enumerate(hits, 1):
        how = "graph" if h.get("graph_added") else f"cos {h.get('score')}"
        print(f"[{i}] {h.get('document')} > {h.get('breadcrumb')} | p.{h.get('page_number')} "
              f"| {h.get('echelon')} | {h.get('content_type')} | {how}")
        print("    " + " ".join((h.get("text") or "").split())[:900])


def cmd_pending(_args):
    _ensure_dirs()
    names = sorted(n for n in os.listdir(INBOX) if n.endswith(".json"))
    if not names:
        print("(no pending questions)")
    for n in names:
        q = _load(n[:-5])
        print(f"{q['id']}  scope={q.get('scope') or '-'}  {q['question']}")


def cmd_show(args):
    print(json.dumps(_load(args.id), ensure_ascii=False, indent=2))


def cmd_search(args):
    from server.rag_agent import _get_retriever
    r = _get_retriever()
    _load(args.id)
    if args.scope:
        groups = _run_tool(args.id, "search_echelon_hierarchy",
                           {"query": args.query, "top_echelon": args.scope},
                           lambda: r.search_echelon_hierarchy(args.query, args.scope,
                                                              n_per_echelon=args.n))
        for g in groups:
            _print_hits(g["hits"], f"echelon: {g['echelon']}")
    else:
        tool_input = {"query": args.query}
        if args.echelon:
            tool_input["echelon"] = args.echelon
        hits = _run_tool(args.id, "search_doctrine", tool_input,
                         lambda: r.search_doctrine(args.query, echelon=args.echelon,
                                                   n_results=args.n))
        _print_hits(hits)


def cmd_graph(args):
    from config import RELATES_TO_MIN_CONFIDENCE
    from server.rag_agent import _get_retriever
    g = _get_retriever().graph
    if g is None:
        sys.exit("graph offline")
    data = _run_tool(args.id, "query_graph", {"entity": args.entity}, lambda: {
        "entity": args.entity,
        "related": g.related_entities(args.entity, min_confidence=RELATES_TO_MIN_CONFIDENCE),
        "defined_in": g.chunks_for_entity(args.entity),
    })
    for rel in data["related"][:25]:
        print(f"{rel['entity']} --{rel['relation']}--> {rel['other']} ({rel['document']}): "
              f"{(rel.get('evidence') or '')[:160]}")
    for c in data["defined_in"]:
        print(f"defined in: {c['document']} p.{c['page_number']} {c['breadcrumb']}")


def _finish(qid: str):
    src = os.path.join(INBOX, f"{qid}.json")
    if os.path.exists(src):
        os.replace(src, os.path.join(DONE, f"{qid}.json"))


def cmd_answer(args):
    _load(args.id)
    with open(args.file, encoding="utf-8") as f:
        text = f.read()
    _append(args.id, {"type": "token", "text": text})
    _append(args.id, {"type": "done"})
    _finish(args.id)
    print(f"answered {args.id}")


def cmd_fail(args):
    _append(args.id, {"type": "error", "message": args.message})
    _finish(args.id)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(prog="python -m server.bridge")
    sub = p.add_subparsers(required=True)
    sub.add_parser("pending").set_defaults(fn=cmd_pending)
    s = sub.add_parser("show"); s.add_argument("id"); s.set_defaults(fn=cmd_show)
    s = sub.add_parser("search"); s.add_argument("id"); s.add_argument("query")
    s.add_argument("--scope"); s.add_argument("--echelon"); s.add_argument("-n", type=int, default=5)
    s.set_defaults(fn=cmd_search)
    s = sub.add_parser("graph"); s.add_argument("id"); s.add_argument("entity"); s.set_defaults(fn=cmd_graph)
    s = sub.add_parser("answer"); s.add_argument("id"); s.add_argument("file"); s.set_defaults(fn=cmd_answer)
    s = sub.add_parser("fail"); s.add_argument("id"); s.add_argument("message"); s.set_defaults(fn=cmd_fail)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
