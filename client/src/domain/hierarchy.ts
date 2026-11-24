import type { CorpusDocument, Echelon } from "@/api/types";
import { echelonRank } from "./echelons";
import type { TracedHit } from "./trace";

/**
 * The doctrine tree the retrieved passages hang from:
 *   corpus > document (one per echelon manual) > chapter > section > subsection > page
 * Built only from what was retrieved, so it shows the path the answer took
 * through each manual's table of contents.
 */
export type TreeLevel = "corpus" | "document" | "chapter" | "section" | "subsection" | "page";

export interface TreeNode {
  id: string;
  label: string;
  level: TreeLevel;
  echelon?: Echelon;
  children: TreeNode[];
  /** Passages at or below this node. */
  hitCount: number;
  /** Page leaves only. */
  hits?: TracedHit[];
  /** Some passage below came from graph expansion rather than vector search. */
  viaGraph: boolean;
}

const LEVELS: TreeLevel[] = ["chapter", "section", "subsection"];

export function splitBreadcrumb(breadcrumb: string): string[] {
  return breadcrumb.split(" > ").map((s) => s.trim()).filter(Boolean);
}

export function buildHierarchy(hits: TracedHit[], documents: CorpusDocument[]): TreeNode {
  const root: TreeNode = { id: "corpus", label: "הספרייה", level: "corpus", children: [], hitCount: 0, viaGraph: false };

  const child = (parent: TreeNode, id: string, make: () => Omit<TreeNode, "children" | "hitCount" | "viaGraph">) => {
    let node = parent.children.find((c) => c.id === id);
    if (!node) {
      node = { ...make(), children: [], hitCount: 0, viaGraph: false };
      parent.children.push(node);
    }
    return node;
  };

  for (const hit of hits) {
    const meta = documents.find((d) => d.file === hit.source_file);
    const echelon = hit.echelon || meta?.echelon;
    const path: TreeNode[] = [root];
    let node = child(root, hit.source_file, () => ({
      id: hit.source_file,
      label: meta?.title ?? hit.document ?? hit.source_file,
      level: "document",
      echelon,
    }));
    path.push(node);

    splitBreadcrumb(hit.breadcrumb).slice(0, LEVELS.length).forEach((label, depth) => {
      const id = `${node.id}>${label}`;
      node = child(node, id, () => ({ id, label, level: LEVELS[depth], echelon }));
      path.push(node);
    });

    const pageId = `${node.id}#p${hit.page_number ?? "?"}`;
    const page = child(node, pageId, () => ({
      id: pageId,
      label: hit.page_number != null ? `עמ' ${hit.page_number}` : "עמ' ?",
      level: "page",
      echelon,
      hits: [],
    }));
    page.hits!.push(hit);
    path.push(page);

    for (const n of path) {
      n.hitCount += 1;
      if (hit.graph_added) n.viaGraph = true;
    }
  }

  // Manuals top-down by echelon; pages in page order; the rest in retrieval order.
  root.children.sort((a, b) => echelonRank(a.echelon ?? "") - echelonRank(b.echelon ?? ""));
  const sortPages = (n: TreeNode) => {
    if (n.children.every((c) => c.level === "page")) {
      n.children.sort((a, b) => (a.hits?.[0]?.page_number ?? 0) - (b.hits?.[0]?.page_number ?? 0));
    }
    n.children.forEach(sortPages);
  };
  sortPages(root);
  return root;
}

/** Depth-first order, for staggered reveal animations. */
export function flatten(node: TreeNode, depth = 0, out: { node: TreeNode; depth: number }[] = []) {
  out.push({ node, depth });
  node.children.forEach((c) => flatten(c, depth + 1, out));
  return out;
}
