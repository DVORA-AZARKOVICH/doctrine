import type { AgentEvent, Echelon, Hit, RunMode } from "@/api/types";
import { getTool, type ToolResult } from "@/tools/registry";

/**
 * One agent run as UI state, folded from the SSE event stream. Pure: no I/O,
 * so it is unit-tested and shared by every view.
 */
export interface ToolStep {
  id: string;
  tool: string;
  input: Record<string, unknown>;
  status: "running" | "done";
  /** Text the agent wrote just before this call ("I'll search..."). */
  preface: string;
  result?: ToolResult;
  startedAt: number;
  finishedAt?: number;
}

export type RunStatus = "idle" | "streaming" | "done" | "error" | "cancelled";

export interface RunState {
  question: string;
  mode: RunMode;
  scope?: Echelon;
  status: RunStatus;
  steps: ToolStep[];
  /** Text since the last tool call: the answer once the run is done. */
  answer: string;
  error?: string;
  /** Session mode: the bridge queue id while waiting for the session. */
  queueId?: string;
  startedAt?: number;
  finishedAt?: number;
}

export type RunAction =
  | { type: "start"; question: string; scope?: Echelon; mode: RunMode; at: number }
  | { type: "event"; event: AgentEvent; at: number }
  | { type: "cancel"; at: number }
  | { type: "fail"; message: string; at: number }
  | { type: "reset" };

export const initialRun: RunState = { question: "", mode: "agent", status: "idle", steps: [], answer: "" };

export function runReducer(state: RunState, action: RunAction): RunState {
  switch (action.type) {
    case "reset":
      return initialRun;
    case "start":
      return {
        ...initialRun,
        question: action.question,
        scope: action.scope,
        mode: action.mode,
        status: "streaming",
        startedAt: action.at,
      };
    case "cancel":
      return state.status === "streaming"
        ? { ...state, status: "cancelled", finishedAt: action.at }
        : state;
    case "fail":
      return { ...state, status: "error", error: action.message, finishedAt: action.at };
    case "event":
      return state.status === "streaming" ? applyEvent(state, action.event, action.at) : state;
  }
}

function applyEvent(state: RunState, event: AgentEvent, at: number): RunState {
  switch (event.type) {
    case "queued":
      return { ...state, queueId: event.id };
    case "token":
      return { ...state, answer: state.answer + event.text };
    case "tool_call":
      return {
        ...state,
        answer: "",
        steps: [...state.steps, {
          id: event.id,
          tool: event.tool,
          input: event.input,
          status: "running",
          preface: state.answer.trim(),
          startedAt: at,
        }],
      };
    case "tool_result":
      return {
        ...state,
        steps: state.steps.map((s) =>
          s.id === event.id
            ? { ...s, status: "done", finishedAt: at, result: getTool(s.tool).parse(event.data, event.content) }
            : s),
      };
    case "done":
      return { ...state, status: "done", finishedAt: at };
    case "error":
      return { ...state, status: "error", error: event.message, finishedAt: at };
  }
}

// -- selectors ---------------------------------------------------------------

export interface TracedHit extends Hit {
  /** Stable key: same passage from two searches counts once. */
  key: string;
  stepId: string;
}

export function hitKey(h: Hit): string {
  return `${h.source_file}|${h.page_number}|${h.breadcrumb}|${h.text.slice(0, 64)}`;
}

/** Every passage the run retrieved, first occurrence wins, in retrieval order. */
export function collectHits(steps: ToolStep[]): TracedHit[] {
  const seen = new Set<string>();
  const out: TracedHit[] = [];
  const push = (h: Hit, stepId: string) => {
    const key = hitKey(h);
    if (seen.has(key)) return;
    seen.add(key);
    out.push({ ...h, key, stepId });
  };
  for (const s of steps) {
    if (s.result?.kind === "hits") s.result.hits.forEach((h) => push(h, s.id));
    if (s.result?.kind === "groups") s.result.groups.forEach((g) => g.hits.forEach((h) => push(h, s.id)));
  }
  return out;
}

/** Which retrieval layers this run actually touched — drives which views show. */
export function layersUsed(steps: ToolStep[]) {
  const hits = collectHits(steps);
  const layers = new Set(steps.map((s) => getTool(s.tool).layer));
  const topDown = steps.some((s) => s.tool === "search_echelon_hierarchy");
  return {
    // search_echelon_hierarchy runs a vector search per echelon.
    vector: layers.has("vector") || topDown,
    hierarchy: hits.length > 0 || layers.has("hierarchy"),
    topDown,
    graph: layers.has("graph") || hits.some((h) => h.graph_added),
  };
}

/** Source files that contributed at least one passage (the shelf lights them). */
export function filesTouched(steps: ToolStep[]): Set<string> {
  return new Set(collectHits(steps).map((h) => h.source_file));
}
