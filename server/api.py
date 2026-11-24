"""HTTP API over the doctrine agent, for the web client in ./client.

Run from the project root:
    python -m uvicorn server.api:app --port 8000

Endpoints:
    GET  /api/health        graph online?, heading route
    GET  /api/documents     the corpus manifest (file, title, branch, echelon)
    GET  /api/echelons      corpus echelons, highest first
    GET  /api/graph/status  knowledge-graph node / edge counts
    POST /api/ask           {question, scope?} -> text/event-stream (Claude agent)
    POST /api/retrieve      {question, scope?} -> text/event-stream (no Claude)
    POST /api/session-ask   {question, scope?} -> text/event-stream (Claude Code session)

/api/ask streams the agent's run as Server-Sent Events, one per agent event
(see DoctrineAgent.ask_events): `tool_call`, `tool_result`, `token`, then
`done` or `error`. tool_result carries the tool's raw text plus `data`, the
parsed JSON when the tool returned JSON (search hits, graph results, groups).
"""
import json
import time
from typing import Iterator, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from config import ECHELON_ORDER

load_dotenv()

# How long /api/session-ask waits for a Claude Code session to answer.
SESSION_TIMEOUT_S = 15 * 60

app = FastAPI(title="Doctrine RAG API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _retriever():
    # Imported lazily so the app object can load without a vector store.
    from server.rag_agent import _get_retriever
    return _get_retriever()


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    # Top echelon for a top-down search (battalion | company | platoon).
    scope: Optional[str] = None


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _parse_json(text: str):
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


@app.get("/api/health")
def health():
    r = _retriever()
    return {"graph": r.graph is not None, "heading_route": r.heading_route}


@app.get("/api/documents")
def documents():
    return _retriever().list_documents()


@app.get("/api/echelons")
def echelons():
    return _retriever().echelons_from(ECHELON_ORDER[0])


@app.get("/api/graph/status")
def graph_status():
    r = _retriever()
    if r.graph is None:
        return {"online": False, "nodes": {}, "edges": {}}
    nodes, rels = r.graph.counts()
    return {"online": True, "nodes": nodes, "edges": rels}


@app.post("/api/ask")
def ask(req: AskRequest):
    scope = (req.scope or "").strip().lower() or None
    if scope and not _retriever().echelons_from(scope):
        raise HTTPException(400, f"unknown echelon '{scope}'")
    # Same scope prefix the CLI uses; the system prompt keys on it.
    question = f"[Search scope: from {scope} down]\n{req.question}" if scope else req.question

    def events() -> Iterator[str]:
        from server.rag_agent import DoctrineAgent
        try:
            for ev in DoctrineAgent().ask_events(question):
                kind = ev.pop("type")
                if kind == "tool_result":
                    ev["data"] = _parse_json(ev["content"])
                yield _sse(kind, ev)
            yield _sse("done", {})
        except Exception as e:  # noqa: BLE001 — report to the client, end the stream
            yield _sse("error", {"message": str(e)})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.post("/api/session-ask")
def session_ask(req: AskRequest):
    """Queue the question for an interactive Claude Code session (server/bridge.py)
    and stream back whatever that session writes to the outbox. No API credit.
    A comment line every few seconds keeps the connection open while waiting;
    gives up after SESSION_TIMEOUT_S if no session answers."""
    from server import bridge
    scope = (req.scope or "").strip().lower() or None
    if scope and not _retriever().echelons_from(scope):
        raise HTTPException(400, f"unknown echelon '{scope}'")
    qid = bridge.enqueue(req.question, scope)

    def events() -> Iterator[str]:
        offset, waited, last_beat = 0, 0.0, 0.0
        yield _sse("queued", {"id": qid})
        while waited < SESSION_TIMEOUT_S:
            new, offset = bridge.read_events(qid, offset)
            for ev in new:
                kind = ev.pop("type")
                yield _sse(kind, ev)
                if kind in ("done", "error"):
                    return
            time.sleep(0.5)
            waited += 0.5
            if waited - last_beat >= 5:
                last_beat = waited
                yield ": waiting\n\n"
        yield _sse("error", {"message": "No Claude Code session answered in time. "
                                        "The question stays queued: " + qid})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.post("/api/retrieve")
def retrieve(req: AskRequest):
    """Retrieval only: no Claude call, only the query embedding (OpenAI).

    Runs what the agent's tools would run, chosen by fixed rules instead of
    by the agent: with a scope, search_echelon_hierarchy from that echelon
    down; without, search_doctrine. Then, if a graph concept is named in the
    question (string match, see GraphStore.entities_in_text), the
    query_graph entity lookup on it. Streams the same events as /api/ask,
    with no tokens: there is no written answer."""
    scope = (req.scope or "").strip().lower() or None
    retriever = _retriever()
    if scope and not retriever.echelons_from(scope):
        raise HTTPException(400, f"unknown echelon '{scope}'")

    def step(step_id: str, tool: str, tool_input: dict, run) -> Iterator[str]:
        yield _sse("tool_call", {"id": step_id, "tool": tool, "input": tool_input})
        data = run()
        yield _sse("tool_result", {"id": step_id, "data": data,
                                   "content": json.dumps(data, ensure_ascii=False)})

    def events() -> Iterator[str]:
        from config import RELATES_TO_MIN_CONFIDENCE
        try:
            q = req.question
            if scope:
                top: str = scope
                yield from step("r1", "search_echelon_hierarchy",
                                {"query": q, "top_echelon": top},
                                lambda: retriever.search_echelon_hierarchy(q, top))
            else:
                yield from step("r1", "search_doctrine", {"query": q},
                                lambda: retriever.search_doctrine(q))
            graph = retriever.graph
            if graph is not None:
                entities = graph.entities_in_text(q)
                if entities:
                    name = entities[0]
                    yield from step("r2", "query_graph", {"entity": name},
                                    lambda g=graph: {
                                        "entity": name,
                                        "related": g.related_entities(
                                            name, min_confidence=RELATES_TO_MIN_CONFIDENCE),
                                        "defined_in": g.chunks_for_entity(name),
                                    })
            yield _sse("done", {})
        except Exception as e:  # noqa: BLE001 — report to the client, end the stream
            yield _sse("error", {"message": str(e)})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
