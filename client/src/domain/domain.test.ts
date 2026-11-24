import { describe, expect, it } from "vitest";
import "@/tools/builtin";
import { MockDoctrineClient } from "@/api/mockClient";
import { parseBlock } from "@/api/sse";
import type { AgentEvent, CorpusDocument } from "@/api/types";
import { buildHierarchy } from "./hierarchy";
import { buildKnowledgeGraph } from "./knowledgeGraph";
import { collectHits, initialRun, layersUsed, runReducer, type RunState } from "./trace";

async function replay(): Promise<{ run: RunState; documents: CorpusDocument[] }> {
  const client = new MockDoctrineClient(1000);
  let run = runReducer(initialRun, { type: "start", question: "q", mode: "agent", at: 0 });
  let t = 1;
  for await (const event of client.ask({ question: "q", scope: "company" })) {
    run = runReducer(run, { type: "event", event, at: t++ });
  }
  return { run, documents: await client.documents() };
}

describe("runReducer", () => {
  it("moves text written before a tool call into that step's preface", () => {
    const events: AgentEvent[] = [
      { type: "token", text: "Searching." },
      { type: "tool_call", id: "a", tool: "search_doctrine", input: { query: "x" } },
      { type: "tool_result", id: "a", content: "[]", data: [] },
      { type: "token", text: "Answer" },
      { type: "done" },
    ];
    const run = events.reduce(
      (s, event, i) => runReducer(s, { type: "event", event, at: i }),
      runReducer(initialRun, { type: "start", question: "q", mode: "agent", at: 0 }),
    );
    expect(run.status).toBe("done");
    expect(run.steps[0].preface).toBe("Searching.");
    expect(run.steps[0].result).toEqual({ kind: "hits", hits: [] });
    expect(run.answer).toBe("Answer");
  });

  it("ignores events after a cancel", () => {
    let run = runReducer(initialRun, { type: "start", question: "q", mode: "agent", at: 0 });
    run = runReducer(run, { type: "cancel", at: 1 });
    run = runReducer(run, { type: "event", event: { type: "token", text: "late" }, at: 2 });
    expect(run.status).toBe("cancelled");
    expect(run.answer).toBe("");
  });

  it("keeps unknown tools as raw text", () => {
    let run = runReducer(initialRun, { type: "start", question: "q", mode: "agent", at: 0 });
    run = runReducer(run, { type: "event", event: { type: "tool_call", id: "z", tool: "new_tool", input: {} }, at: 1 });
    run = runReducer(run, { type: "event", event: { type: "tool_result", id: "z", content: "raw", data: null }, at: 2 });
    expect(run.steps[0].result).toEqual({ kind: "text", text: "raw" });
  });
});

describe("demo run", () => {
  it("uses hierarchy and graph layers", async () => {
    const { run } = await replay();
    expect(layersUsed(run.steps)).toEqual({ vector: true, hierarchy: true, topDown: true, graph: true });
  });

  it("builds the tree top-down, company manual before platoon", async () => {
    const { run, documents } = await replay();
    const tree = buildHierarchy(collectHits(run.steps), documents);
    expect(tree.children.map((c) => c.echelon)).toEqual(["company", "platoon"]);
    expect(tree.hitCount).toBe(collectHits(run.steps).length);
    expect(tree.children[1].viaGraph).toBe(true);
  });

  it("links the queried concept to its typed relations", async () => {
    const { run, documents } = await replay();
    const g = buildKnowledgeGraph(run.steps, documents);
    const ids = new Set(g.nodes.map((n) => n.id));
    for (const l of g.links) {
      expect(ids.has(l.source)).toBe(true);
      expect(ids.has(l.target)).toBe(true);
    }
    expect(g.links.some((l) => l.kind === "relation" && l.label === "is a type of")).toBe(true);
    expect(g.links.some((l) => l.kind === "expanded")).toBe(true);
  });
});

describe("retrieval mode", () => {
  it("replays the same searches with no answer text", async () => {
    const client = new MockDoctrineClient(1000);
    let run = runReducer(initialRun, { type: "start", question: "q", mode: "retrieval", at: 0 });
    for await (const event of client.retrieve({ question: "q" })) {
      run = runReducer(run, { type: "event", event, at: 1 });
    }
    expect(run.mode).toBe("retrieval");
    expect(run.status).toBe("done");
    expect(run.answer).toBe("");
    expect(run.steps.map((s) => s.tool)).toEqual(["search_echelon_hierarchy", "query_graph"]);
    expect(run.steps[0].preface).toBe("");
  });
});

describe("parseBlock", () => {
  it("reads event name and joins multi-line data", () => {
    expect(parseBlock("event: token\ndata: {\"a\":\ndata: 1}")).toEqual({ event: "token", data: "{\"a\":\n1}" });
    expect(parseBlock(": comment")).toBeNull();
  });
});
