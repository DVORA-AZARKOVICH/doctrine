import type {
  AgentEvent, AskRequest, CorpusDocument, Echelon, GraphStatus, Health,
} from "./types";

/**
 * The one seam between the UI and a backend. Components and hooks depend on
 * this interface only, so a new transport (WebSocket, another agent server,
 * recorded runs) is a new implementation, not a UI change.
 */
export interface DoctrineClient {
  health(signal?: AbortSignal): Promise<Health>;
  documents(signal?: AbortSignal): Promise<CorpusDocument[]>;
  /** Corpus echelons, highest first. */
  echelons(signal?: AbortSignal): Promise<Echelon[]>;
  graphStatus(signal?: AbortSignal): Promise<GraphStatus>;
  /** Streams one agent run. Ends after a `done` or `error` event. */
  ask(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent>;
  /** Same events without Claude: the searches only, no tokens. */
  retrieve(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent>;
  /** Queued for an interactive Claude Code session (server/bridge.py); emits `queued` first. */
  askSession(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent>;
}

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "ApiError";
  }
}
