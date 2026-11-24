/**
 * Wire contract with the doctrine API (server/api.py).
 *
 * These types mirror what the Python side actually sends: the hit dict built by
 * DoctrineRetriever._hit_from_meta, the per-echelon groups of
 * search_echelon_hierarchy, the graph_store query rows, and the SSE events of
 * DoctrineAgent.ask_events. Change them together with the server.
 */

/** Corpus echelons are open-ended strings; these are the ones the corpus has today. */
export type Echelon = "battalion" | "company" | "platoon" | (string & {});

export type ContentType = "battle_drill" | "tactical_procedure" | "general" | (string & {});

export interface CorpusDocument {
  file: string;
  title: string;
  branch: string;
  echelon: Echelon;
  language: string;
}

/** One retrieved passage — the retrieval contract every tool path returns. */
export interface Hit {
  text: string;
  /** "Chapter 3: Offense > SECTION II – ... > SUBSECTION" */
  breadcrumb: string;
  document: string;
  source_file: string;
  page_number: number | null;
  branch: string;
  echelon: Echelon;
  content_type: ContentType;
  /** Cosine similarity for vector hits; null for chunks the graph added. */
  score: number | null;
  /** True when the knowledge graph (not the vector search) contributed this chunk. */
  graph_added?: boolean;
}

/** search_echelon_hierarchy: one group per echelon, highest first. */
export interface EchelonGroup {
  echelon: Echelon;
  documents: string[];
  hits: Hit[];
}

export interface GraphRelation {
  entity: string;
  /** source_file of the manual the relation was extracted from */
  document: string;
  relation: string;
  confidence: number;
  other: string;
  other_type: string;
  evidence: string | null;
}

export interface GraphChunkRef {
  chunk_id: string;
  page_number: number | null;
  breadcrumb: string;
  document: string;
}

/** query_graph returns exactly one of these shapes, keyed by the argument used. */
export type GraphQueryResult =
  | { entity: string; related: GraphRelation[]; defined_in: GraphChunkRef[] }
  | { section: string; entities: { name: string; type: string; pages: number[] }[] }
  | { chapter: string; references: { target_type: string; target: string }[] };

export interface BattleDrill {
  name: string;
  trigger?: string;
  immediate_actions?: string[];
  source_file?: string;
  [key: string]: unknown;
}

export interface Health {
  graph: boolean;
  heading_route: string;
}

export interface GraphStatus {
  online: boolean;
  nodes: Record<string, number>;
  edges: Record<string, number>;
}

/** Server-Sent Events from POST /api/ask, /api/retrieve and /api/session-ask. */
export type AgentEvent =
  | { type: "queued"; id: string }
  | { type: "tool_call"; id: string; tool: string; input: Record<string, unknown> }
  | { type: "tool_result"; id: string; content: string; data: unknown }
  | { type: "token"; text: string }
  | { type: "done" }
  | { type: "error"; message: string };

/** "agent": Claude decides the searches and writes an answer (/api/ask).
 *  "retrieval": fixed searches, no Claude, no written answer (/api/retrieve).
 *  "session": queued for an open Claude Code session to answer (/api/session-ask). */
export type RunMode = "agent" | "retrieval" | "session";

export interface AskRequest {
  question: string;
  /** Top echelon for a top-down search; undefined lets the agent decide. */
  scope?: Echelon;
}
