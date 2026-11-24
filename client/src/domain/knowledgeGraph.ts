import type { CorpusDocument, Echelon } from "@/api/types";
import { splitBreadcrumb } from "./hierarchy";
import { collectHits, type ToolStep } from "./trace";

/**
 * The run as a knowledge graph: the agent's queries, the passages they
 * reached, the sections and manuals those passages sit in, and the concepts
 * and typed relations query_graph returned. Mirrors the Neo4j model
 * (Document / Section / Chunk / Entity, RELATES_TO), scoped to this run.
 */
export type GraphNodeKind = "query" | "document" | "section" | "passage" | "entity" | "reference";

export type GraphLinkKind =
  | "retrieved"   // query -> passage, vector search
  | "expanded"    // query -> passage, added by graph expansion
  | "part_of"     // passage -> section -> document
  | "relation"    // entity -> entity (RELATES_TO, labelled)
  | "defined_in"  // entity -> passage
  | "references"; // chapter -> section it cross-references

export interface GraphNode {
  id: string;
  label: string;
  kind: GraphNodeKind;
  echelon?: Echelon;
  detail?: string;
}

export interface GraphLink {
  source: string;
  target: string;
  kind: GraphLinkKind;
  label?: string;
  detail?: string;
}

export interface KnowledgeGraph {
  nodes: GraphNode[];
  links: GraphLink[];
}

export function buildKnowledgeGraph(steps: ToolStep[], documents: CorpusDocument[]): KnowledgeGraph {
  const nodes = new Map<string, GraphNode>();
  const links = new Map<string, GraphLink>();
  const node = (n: GraphNode) => {
    if (!nodes.has(n.id)) nodes.set(n.id, n);
    return n.id;
  };
  const link = (l: GraphLink) => links.set(`${l.source}|${l.target}|${l.kind}|${l.label ?? ""}`, l);
  const docMeta = (file: string) => documents.find((d) => d.file === file);

  const docNode = (file: string) => {
    const meta = docMeta(file);
    return node({ id: `doc:${file}`, label: meta?.title ?? file, kind: "document", echelon: meta?.echelon, detail: file });
  };
  const sectionNode = (file: string, breadcrumb: string) => {
    const parts = splitBreadcrumb(breadcrumb).slice(0, 2);
    if (!parts.length) return docNode(file);
    const id = node({
      id: `sec:${file}:${parts.join(">")}`,
      label: parts[parts.length - 1],
      kind: "section",
      echelon: docMeta(file)?.echelon,
      detail: parts.join(" › "),
    });
    link({ source: id, target: docNode(file), kind: "part_of" });
    return id;
  };
  const passageNode = (file: string, page: number | null, breadcrumb: string) => {
    const id = node({
      id: `p:${file}:${page}`,
      label: `עמ' ${page ?? "?"}`,
      kind: "passage",
      echelon: docMeta(file)?.echelon,
      detail: `${docMeta(file)?.title ?? file} › ${breadcrumb}`,
    });
    link({ source: id, target: sectionNode(file, breadcrumb), kind: "part_of" });
    return id;
  };

  for (const step of steps) {
    const r = step.result;
    if (!r) continue;

    if (r.kind === "hits" || r.kind === "groups") {
      const q = node({ id: `q:${step.id}`, label: String(step.input.query ?? step.tool), kind: "query" });
      for (const h of collectHits([step])) {
        link({
          source: q,
          target: passageNode(h.source_file, h.page_number, h.breadcrumb),
          kind: h.graph_added ? "expanded" : "retrieved",
          detail: h.score != null ? `cos ${h.score.toFixed(2)}` : "graph",
        });
      }
    }

    if (r.kind === "graph") {
      const g = r.graph;
      if ("related" in g) {
        const e = node({ id: `e:${g.entity.toLowerCase()}`, label: g.entity, kind: "entity" });
        for (const rel of g.related) {
          const other = node({ id: `e:${rel.other.toLowerCase()}`, label: rel.other, kind: "entity", detail: rel.other_type });
          const from = node({ id: `e:${rel.entity.toLowerCase()}`, label: rel.entity, kind: "entity" });
          link({
            source: from, target: other, kind: "relation", label: rel.relation,
            detail: rel.evidence ?? undefined,
          });
          if (from !== e) link({ source: e, target: from, kind: "relation", label: "same concept" });
        }
        for (const c of g.defined_in) {
          link({ source: e, target: passageNode(c.document, c.page_number, c.breadcrumb), kind: "defined_in" });
        }
      } else if ("entities" in g) {
        const s = node({ id: `sq:${g.section}`, label: g.section, kind: "section" });
        for (const ent of g.entities) {
          link({
            source: node({ id: `e:${ent.name.toLowerCase()}`, label: ent.name, kind: "entity", detail: ent.type }),
            target: s, kind: "defined_in", detail: `עמ' ${ent.pages.join(", ")}`,
          });
        }
      } else {
        const c = node({ id: `cq:${g.chapter}`, label: g.chapter, kind: "section" });
        for (const ref of g.references) {
          link({
            source: c,
            target: node({ id: `ref:${ref.target}`, label: ref.target, kind: "reference", detail: ref.target_type }),
            kind: "references",
          });
        }
      }
    }
  }

  return { nodes: [...nodes.values()], links: [...links.values()] };
}
