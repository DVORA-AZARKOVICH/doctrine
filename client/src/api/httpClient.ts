import { ApiError, type DoctrineClient } from "./DoctrineClient";
import { readSse } from "./sse";
import type {
  AgentEvent, AskRequest, CorpusDocument, Echelon, GraphStatus, Health,
} from "./types";

const EVENT_TYPES = new Set(["queued", "tool_call", "tool_result", "token", "done", "error"]);

/** DoctrineClient over the FastAPI server in server/api.py. */
export class HttpDoctrineClient implements DoctrineClient {
  constructor(private readonly baseUrl = "") {}

  private async getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, { signal });
    if (!res.ok) throw new ApiError(`${path}: HTTP ${res.status}`, res.status);
    return (await res.json()) as T;
  }

  health(signal?: AbortSignal) {
    return this.getJson<Health>("/api/health", signal);
  }

  documents(signal?: AbortSignal) {
    return this.getJson<CorpusDocument[]>("/api/documents", signal);
  }

  echelons(signal?: AbortSignal) {
    return this.getJson<Echelon[]>("/api/echelons", signal);
  }

  graphStatus(signal?: AbortSignal) {
    return this.getJson<GraphStatus>("/api/graph/status", signal);
  }

  ask(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    return this.stream("/api/ask", request, signal);
  }

  retrieve(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    return this.stream("/api/retrieve", request, signal);
  }

  askSession(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    return this.stream("/api/session-ask", request, signal);
  }

  private async *stream(path: string, request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(request),
      signal,
    });
    if (!res.ok || !res.body) {
      let detail = `HTTP ${res.status}`;
      try {
        detail = ((await res.json()) as { detail?: string }).detail ?? detail;
      } catch {
        /* body was not JSON */
      }
      throw new ApiError(detail, res.status);
    }
    for await (const msg of readSse(res.body, signal)) {
      if (!EVENT_TYPES.has(msg.event)) continue;
      const payload = JSON.parse(msg.data) as Record<string, unknown>;
      yield { type: msg.event, ...payload } as AgentEvent;
      if (msg.event === "done" || msg.event === "error") return;
    }
  }
}
