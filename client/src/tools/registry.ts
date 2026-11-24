import type {
  BattleDrill, CorpusDocument, EchelonGroup, GraphQueryResult, Hit,
} from "@/api/types";
import type { IconName } from "@/components/Icon";

/**
 * How the UI understands one agent tool. The server's tools are plain
 * functions returning text/JSON; a descriptor says what the call means (its
 * retrieval layer), how to summarise its input, and how to turn its output
 * into a typed result the views can draw. A new agent tool = one
 * registerTool() call; unknown tools still show up through the fallback.
 */
export type RetrievalLayer =
  | "vector"     // semantic search over chunks
  | "hierarchy"  // the TOC tree / echelon ladder
  | "graph"      // Neo4j knowledge graph
  | "catalog";   // corpus metadata (documents, drill index)

export type ToolResult =
  | { kind: "hits"; hits: Hit[] }
  | { kind: "groups"; groups: EchelonGroup[] }
  | { kind: "graph"; graph: GraphQueryResult }
  | { kind: "documents"; documents: CorpusDocument[] }
  | { kind: "drills"; drills: BattleDrill[] }
  | { kind: "text"; text: string };

export interface ToolDescriptor {
  name: string;
  layer: RetrievalLayer;
  /** Short Hebrew label for the trail. */
  label: string;
  icon: IconName;
  /** One line describing this call, from its input. */
  describe(input: Record<string, unknown>): string;
  parse(data: unknown, raw: string): ToolResult;
}

const registry = new Map<string, ToolDescriptor>();

export function registerTool(descriptor: ToolDescriptor): void {
  registry.set(descriptor.name, descriptor);
}

export function getTool(name: string): ToolDescriptor {
  return registry.get(name) ?? fallback(name);
}

export function registeredTools(): ToolDescriptor[] {
  return [...registry.values()];
}

function fallback(name: string): ToolDescriptor {
  return {
    name,
    layer: "catalog",
    label: name,
    icon: "tool",
    describe: (input) => Object.values(input).filter(Boolean).map(String).join(" · "),
    parse: (_data, raw) => ({ kind: "text", text: raw }),
  };
}

/** Count of items a result holds, for the trail's "n results" badge. */
export function resultSize(result: ToolResult | undefined): number | null {
  if (!result) return null;
  switch (result.kind) {
    case "hits": return result.hits.length;
    case "groups": return result.groups.reduce((n, g) => n + g.hits.length, 0);
    case "documents": return result.documents.length;
    case "drills": return result.drills.length;
    case "graph": {
      const g = result.graph;
      if ("related" in g) return g.related.length + g.defined_in.length;
      if ("entities" in g) return g.entities.length;
      return g.references.length;
    }
    case "text": return null;
  }
}
